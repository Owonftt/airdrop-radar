"""
Task Planner Agent
==================
Creates prioritized action plans for users to qualify for airdrop opportunities.
Analyzes wallet state, opportunity requirements, gas costs, and time constraints
to produce an optimized task list.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime
from typing import Any

import httpx

from ..models.schemas import (
    AgentName,
    AgentState,
    AgentStatus,
    AirdropOpportunity,
    TaskItem,
    TaskPriority,
    TaskStatus,
)

logger = logging.getLogger(__name__)

MIMO_API_BASE = os.getenv("MIMO_API_BASE", "https://api.mimo.xiaomi.com/v1")
MIMO_API_KEY = os.getenv("MIMO_API_KEY", "")
MIMO_MODEL = os.getenv("MIMO_MODEL", "MiMo-7B-RL")

SYSTEM_PROMPT = """You are the Task Planner agent in the Airdrop Radar system.
Given a set of airdrop opportunities and a user's wallet context, create an
optimized action plan to maximize airdrop eligibility.

For each task, output a JSON array element:
{
  "airdrop_id": "string",
  "title": "string - concise action",
  "description": "string - detailed step-by-step",
  "priority": "low|medium|high|critical",
  "estimated_gas_usd": number,
  "estimated_time_minutes": number,
  "prerequisites": ["string"],
  "chain": "string",
  "action_url": "string or null"
}

Optimization criteria:
1. Maximize expected value / gas ratio
2. Prioritize deadlines that are closer
3. Group tasks by chain to batch transactions
4. Consider gas price trends (time-of-day optimization)
5. Flag tasks with compounding benefits

Return ONLY valid JSON — no markdown fences or extra text."""


class TaskPlannerAgent:
    """Generates prioritized task plans for airdrop qualification."""

    def __init__(self) -> None:
        self.name = AgentName.TASK_PLANNER
        self.description = (
            "Creates optimized action plans to maximize airdrop eligibility "
            "by analyzing requirements, gas costs, and time constraints."
        )
        self._state = AgentState.IDLE
        self._last_run: datetime | None = None
        self._last_error: str | None = None
        self._total_runs: int = 0

    async def plan(
        self,
        wallet_address: str,
        opportunities: list[AirdropOpportunity],
        max_gas_budget_usd: float | None = None,
    ) -> list[TaskItem]:
        """Generate a task plan for the given wallet and opportunities."""
        self._state = AgentState.RUNNING
        self._total_runs += 1
        start = time.monotonic()

        try:
            if not opportunities:
                return []

            user_prompt = self._build_plan_prompt(wallet_address, opportunities, max_gas_budget_usd)
            raw_response = await self._query_llm(user_prompt)
            tasks = self._parse_tasks(raw_response, wallet_address)

            self._state = AgentState.COMPLETED
            self._last_run = datetime.utcnow()
            self._last_error = None

            elapsed = int((time.monotonic() - start) * 1000)
            logger.info("TaskPlanner generated %d tasks in %dms", len(tasks), elapsed)
            return tasks

        except Exception as exc:
            self._state = AgentState.ERROR
            self._last_error = str(exc)
            logger.exception("TaskPlanner failed")
            raise

    def get_status(self) -> AgentStatus:
        return AgentStatus(
            name=self.name,
            state=self._state,
            last_run=self._last_run,
            last_error=self._last_error,
            total_runs=self._total_runs,
            description=self.description,
        )

    def _build_plan_prompt(
        self,
        wallet_address: str,
        opportunities: list[AirdropOpportunity],
        max_gas_budget: float | None,
    ) -> str:
        opp_summary = []
        for opp in opportunities:
            opp_summary.append(
                {
                    "id": opp.id,
                    "project": opp.project_name,
                    "chain": opp.chain,
                    "status": opp.status.value,
                    "value_range": f"${opp.estimated_value_usd or 0}-${opp.value_range_high_usd or 0}",
                    "confidence": opp.confidence_score,
                    "required_actions": opp.required_actions,
                    "criteria": opp.eligibility_criteria,
                    "deadline": opp.deadline.isoformat() if opp.deadline else None,
                }
            )

        return (
            f"Wallet: {wallet_address}\n"
            f"Gas budget: {'$' + str(max_gas_budget) if max_gas_budget else 'unlimited'}\n\n"
            f"Available opportunities:\n{json.dumps(opp_summary, indent=2)}\n\n"
            f"Create an optimized task plan to qualify for as many high-value "
            f"opportunities as possible within budget constraints."
        )

    async def _query_llm(self, user_prompt: str) -> str:
        if not MIMO_API_KEY:
            logger.warning("No MIMO_API_KEY — using generated task plan")
            return self._generate_demo_tasks()

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{MIMO_API_BASE}/chat/completions",
                headers={
                    "Authorization": f"Bearer {MIMO_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": MIMO_MODEL,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 4096,
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    def _parse_tasks(self, raw: str, wallet_address: str) -> list[TaskItem]:
        json_text = raw.strip()
        if "```" in json_text:
            match = re.search(r"\[.*\]", json_text, re.DOTALL)
            if match:
                json_text = match.group()

        try:
            items: list[dict[str, Any]] = json.loads(json_text)
        except json.JSONDecodeError:
            items = json.loads(self._generate_demo_tasks())

        tasks: list[TaskItem] = []
        for item in items:
            task_id = hashlib.sha256(
                f"{item.get('airdrop_id', '')}:{item.get('title', '')}:{wallet_address}".encode()
            ).hexdigest()[:10]

            try:
                priority = TaskPriority(item.get("priority", "medium").lower())
            except ValueError:
                priority = TaskPriority.MEDIUM

            tasks.append(
                TaskItem(
                    id=f"task-{task_id}",
                    airdrop_id=item.get("airdrop_id", ""),
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    priority=priority,
                    estimated_gas_usd=item.get("estimated_gas_usd"),
                    estimated_time_minutes=item.get("estimated_time_minutes"),
                    prerequisites=item.get("prerequisites", []),
                    chain=item.get("chain", "Ethereum"),
                    action_url=item.get("action_url"),
                )
            )

        # Sort by priority weight
        priority_order = {TaskPriority.CRITICAL: 0, TaskPriority.HIGH: 1, TaskPriority.MEDIUM: 2, TaskPriority.LOW: 3}
        tasks.sort(key=lambda t: priority_order.get(t.priority, 2))
        return tasks

    def _generate_demo_tasks(self) -> str:
        return json.dumps([
            {
                "airdrop_id": "opp-berachain",
                "title": "Provide liquidity on Berachain BEX testnet",
                "description": "Go to bex.berachain.com, connect wallet, provide BERA/HONEY liquidity pool. "
                "This earns BGT (Berachain Governance Token) and establishes on-chain history.",
                "priority": "critical",
                "estimated_gas_usd": 0.0,
                "estimated_time_minutes": 15,
                "prerequisites": ["Testnet BERA from faucet"],
                "chain": "Berachain",
                "action_url": "https://bex.berachain.com",
            },
            {
                "airdrop_id": "opp-eigenlayer",
                "title": "Restake ETH on EigenLayer",
                "description": "Navigate to eigenlayer.xyz, deposit ETH or liquid staking tokens (stETH, rETH). "
                "Delegate to an operator. Maintain position for points accrual.",
                "priority": "high",
                "estimated_gas_usd": 12.50,
                "estimated_time_minutes": 20,
                "prerequisites": ["ETH in wallet", "LST tokens (optional)"],
                "chain": "Ethereum",
                "action_url": "https://app.eigenlayer.xyz",
            },
            {
                "airdrop_id": "opp-monad",
                "title": "Deploy testnet contract on Monad",
                "description": "Connect to Monad testnet RPC, deploy a simple ERC-20 or interact with existing "
                "ecosystem protocols. Use multiple days for activity diversity score.",
                "priority": "high",
                "estimated_gas_usd": 0.0,
                "estimated_time_minutes": 30,
                "prerequisites": ["Monad testnet RPC configured", "Testnet tokens from faucet"],
                "chain": "Monad",
                "action_url": "https://testnet.monad.xyz",
            },
            {
                "airdrop_id": "opp-linea",
                "title": "Bridge ETH to Linea and swap on DEX",
                "description": "Bridge 0.1+ ETH to Linea via official bridge. Swap on Nile or Velocore DEX. "
                "This earns LXP points which may convert to tokens.",
                "priority": "medium",
                "estimated_gas_usd": 8.00,
                "estimated_time_minutes": 15,
                "prerequisites": ["ETH in wallet"],
                "chain": "Linea",
                "action_url": "https://bridge.linea.build",
            },
            {
                "airdrop_id": "opp-scroll",
                "title": "Complete Scroll Sessions quests",
                "description": "Visit scroll.io/sessions, complete available quests. Swap on Skydrome and "
                "Zebra DEXes. Provide liquidity for bonus points.",
                "priority": "medium",
                "estimated_gas_usd": 6.00,
                "estimated_time_minutes": 25,
                "prerequisites": ["ETH bridged to Scroll"],
                "chain": "Scroll",
                "action_url": "https://scroll.io/sessions",
            },
            {
                "airdrop_id": "opp-zksync",
                "title": "Claim ZK tokens on zkSync",
                "description": "Check eligibility at claim.zksync.io and claim before deadline. "
                "Tokens may expire if unclaimed.",
                "priority": "critical",
                "estimated_gas_usd": 3.00,
                "estimated_time_minutes": 5,
                "prerequisites": ["Previously bridged to zkSync Era"],
                "chain": "zkSync Era",
                "action_url": "https://claim.zksync.io",
            },
            {
                "airdrop_id": "opp-hyperlane",
                "title": "Send cross-chain message via Hyperlane",
                "description": "Use Hyperlane warp routes to bridge assets between chains. "
                "Multi-chain activity boosts eligibility score.",
                "priority": "low",
                "estimated_gas_usd": 5.00,
                "estimated_time_minutes": 10,
                "prerequisites": ["Assets on 2+ chains"],
                "chain": "Multi-chain",
                "action_url": "https://app.hyperlane.xyz",
            },
        ], indent=2)
