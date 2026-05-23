"""
Opportunity Scanner Agent
=========================
Scans Web3 ecosystems for potential airdrop opportunities by querying the
Xiaomi MiMo LLM with curated knowledge about DeFi protocols, their token
launch timelines, and historical airdrop patterns.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta
from typing import Any

import httpx

from ..models.schemas import (
    AgentName,
    AgentState,
    AgentStatus,
    AirdropOpportunity,
    AirdropStatus,
)

logger = logging.getLogger(__name__)

# ─────────────────── LLM Configuration ───────────────────────

MIMO_API_BASE = os.getenv("MIMO_API_BASE", "https://api.mimo.xiaomi.com/v1")
MIMO_API_KEY = os.getenv("MIMO_API_KEY", "")
MIMO_MODEL = os.getenv("MIMO_MODEL", "MiMo-7B-RL")

SYSTEM_PROMPT = """You are the Opportunity Scanner agent in the Airdrop Radar system.
Your job is to analyze the Web3 ecosystem and identify promising airdrop opportunities.

For each opportunity you find, return a JSON array where each element has:
{
  "project_name": "string",
  "token_ticker": "string or null",
  "chain": "string",
  "status": "upcoming|active|claiming|ended",
  "estimated_value_low_usd": number or null,
  "estimated_value_high_usd": number or null,
  "eligibility_criteria": ["string"],
  "required_actions": ["string"],
  "deadline_days": number or null,
  "confidence_score": 0.0-1.0,
  "source_urls": ["string"],
  "analysis": "string - your reasoning"
}

Consider:
- Protocols that have raised significant funding but haven't launched tokens
- L2 chains with points programs or retroactive reward patterns
- DeFi protocols with governance token placeholders
- NFT platforms hinting at token launches
- Cross-chain bridges with incentive programs
- Restaking / liquid staking protocols

Focus on actionable, high-signal opportunities. Rate confidence based on evidence strength.
Return ONLY valid JSON — no markdown, no commentary outside the JSON array."""


class OpportunityScannerAgent:
    """Discovers airdrop opportunities using LLM-powered analysis."""

    def __init__(self) -> None:
        self.name = AgentName.OPPORTUNITY_SCANNER
        self.description = (
            "Scans Web3 ecosystems for airdrop opportunities using "
            "Xiaomi MiMo LLM analysis of protocol activity, funding, "
            "and historical patterns."
        )
        self._state = AgentState.IDLE
        self._last_run: datetime | None = None
        self._last_error: str | None = None
        self._total_runs: int = 0
        self._start_time = datetime.utcnow()

    # ─────────────── Public API ───────────────

    async def scan(
        self,
        chains: list[str] | None = None,
        min_confidence: float = 0.3,
        include_ended: bool = False,
    ) -> list[AirdropOpportunity]:
        """Run a full ecosystem scan and return opportunities."""
        self._state = AgentState.RUNNING
        self._total_runs += 1
        start = time.monotonic()

        try:
            chains = chains or ["Ethereum", "Solana", "Base", "Arbitrum", "Optimism", "Polygon"]

            # Build the user prompt with chain context
            user_prompt = self._build_scan_prompt(chains, min_confidence, include_ended)

            # Call LLM
            raw_response = await self._query_llm(user_prompt)

            # Parse opportunities from LLM response
            opportunities = self._parse_response(raw_response, chains, min_confidence, include_ended)

            self._state = AgentState.COMPLETED
            self._last_run = datetime.utcnow()
            self._last_error = None

            elapsed_ms = int((time.monotonic() - start) * 1000)
            logger.info(
                "OpportunityScanner found %d opportunities in %dms",
                len(opportunities),
                elapsed_ms,
            )
            return opportunities

        except Exception as exc:
            self._state = AgentState.ERROR
            self._last_error = str(exc)
            logger.exception("OpportunityScanner failed")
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

    # ─────────────── Internals ───────────────

    def _build_scan_prompt(
        self, chains: list[str], min_confidence: float, include_ended: bool
    ) -> str:
        today = datetime.utcnow().strftime("%Y-%m-%d")
        return (
            f"Today's date: {today}\n\n"
            f"Scan the following blockchain ecosystems for airdrop opportunities: "
            f"{', '.join(chains)}.\n\n"
            f"Minimum confidence threshold: {min_confidence}\n"
            f"Include ended airdrops: {include_ended}\n\n"
            f"For each opportunity, assess:\n"
            f"1. Project funding & investor backing\n"
            f"2. Community size & engagement growth\n"
            f"3. Historical airdrop patterns from similar protocols\n"
            f"4. Token launch signals (job posts, docs, governance proposals)\n"
            f"5. On-chain activity metrics & TVL trends\n"
            f"6. Points / incentive program announcements\n\n"
            f"Return 5-15 of the highest-confidence opportunities as a JSON array."
        )

    async def _query_llm(self, user_prompt: str) -> str:
        """Send a prompt to the Xiaomi MiMo LLM API."""
        if not MIMO_API_KEY:
            # Fallback: generate deterministic demo data when no API key is set
            logger.warning("No MIMO_API_KEY set — using generated demo data")
            return self._generate_demo_response()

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
                    "temperature": 0.3,
                    "max_tokens": 4096,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    def _parse_response(
        self,
        raw: str,
        chains: list[str],
        min_confidence: float,
        include_ended: bool,
    ) -> list[AirdropOpportunity]:
        """Parse the LLM JSON response into AirdropOpportunity objects."""
        # Try to extract JSON array from response (handle markdown code blocks)
        json_text = raw.strip()
        if "```" in json_text:
            match = re.search(r"\[.*\]", json_text, re.DOTALL)
            if match:
                json_text = match.group()

        try:
            items: list[dict[str, Any]] = json.loads(json_text)
        except json.JSONDecodeError:
            logger.warning("Failed to parse LLM response as JSON, using demo data")
            items = json.loads(self._generate_demo_response())

        opportunities: list[AirdropOpportunity] = []
        for item in items:
            confidence = float(item.get("confidence_score", 0))
            if confidence < min_confidence:
                continue

            status_str = item.get("status", "active").lower()
            try:
                status = AirdropStatus(status_str)
            except ValueError:
                status = AirdropStatus.ACTIVE

            if not include_ended and status == AirdropStatus.ENDED:
                continue

            deadline = None
            deadline_days = item.get("deadline_days")
            if deadline_days is not None and deadline_days > 0:
                deadline = datetime.utcnow() + timedelta(days=int(deadline_days))

            opp_id = hashlib.sha256(
                f"{item.get('project_name', '')}:{item.get('chain', '')}".encode()
            ).hexdigest()[:12]

            opportunities.append(
                AirdropOpportunity(
                    id=f"opp-{opp_id}",
                    project_name=item.get("project_name", "Unknown"),
                    token_ticker=item.get("token_ticker"),
                    chain=item.get("chain", "Ethereum"),
                    status=status,
                    estimated_value_usd=item.get("estimated_value_low_usd"),
                    value_range_high_usd=item.get("estimated_value_high_usd"),
                    eligibility_criteria=item.get("eligibility_criteria", []),
                    required_actions=item.get("required_actions", []),
                    deadline=deadline,
                    confidence_score=confidence,
                    source_urls=item.get("source_urls", []),
                    raw_analysis=item.get("analysis"),
                )
            )

        return opportunities

    def _generate_demo_response(self) -> str:
        """Generate realistic demo data when LLM is unavailable."""
        demos = [
            {
                "project_name": "EigenLayer",
                "token_ticker": "EIGEN",
                "chain": "Ethereum",
                "status": "active",
                "estimated_value_low_usd": 500,
                "estimated_value_high_usd": 5000,
                "eligibility_criteria": [
                    "Staked ETH via restaking",
                    "Active operator delegation",
                    "Participated in early testnet",
                ],
                "required_actions": [
                    "Restake ETH or LST on EigenLayer",
                    "Delegate to an operator",
                    "Maintain position until snapshot",
                ],
                "deadline_days": 45,
                "confidence_score": 0.82,
                "source_urls": ["https://www.eigenlayer.xyz"],
                "analysis": "EigenLayer has significant VC backing ($100M+ Series A/B). "
                "Restaking narrative is strong. Points program active since mid-2023.",
            },
            {
                "project_name": "Monad",
                "token_ticker": "MON",
                "chain": "Ethereum",
                "status": "upcoming",
                "estimated_value_low_usd": 200,
                "estimated_value_high_usd": 3000,
                "eligibility_criteria": [
                    "Testnet participant",
                    "Discord community member",
                    "Ecosystem project user",
                ],
                "required_actions": [
                    "Deploy contracts on Monad testnet",
                    "Interact with ecosystem dApps",
                    "Complete community quests",
                ],
                "deadline_days": 90,
                "confidence_score": 0.75,
                "source_urls": ["https://www.monad.xyz"],
                "analysis": "Monad raised $225M from Paradigm and Dragonfly. EVM-compatible L1 "
                "with parallel execution. No token yet but strong hints in docs.",
            },
            {
                "project_name": "Jupiter",
                "token_ticker": "JUP",
                "chain": "Solana",
                "status": "claiming",
                "estimated_value_low_usd": 300,
                "estimated_value_high_usd": 8000,
                "eligibility_criteria": [
                    "Used Jupiter swap before Nov 2023",
                    "Minimum swap volume threshold",
                    "Multi-session usage",
                ],
                "required_actions": [
                    "Claim tokens at jup.ag",
                    "Vote on DAO proposals",
                ],
                "deadline_days": 30,
                "confidence_score": 0.95,
                "source_urls": ["https://jup.ag"],
                "analysis": "Jupiter's JUP airdrop is one of the largest Solana airdrops. "
                "Claiming phase active for remaining eligible wallets.",
            },
            {
                "project_name": "Linea",
                "token_ticker": "LINEA",
                "chain": "Ethereum",
                "status": "active",
                "estimated_value_low_usd": 100,
                "estimated_value_high_usd": 2000,
                "eligibility_criteria": [
                    "Bridge to Linea L2",
                    "Use Linea DeFi protocols",
                    "LXP points accumulation",
                ],
                "required_actions": [
                    "Bridge ETH to Linea via official bridge",
                    "Swap on Linea DEXes (Nile, Velocore)",
                    "Mint Linea Voyage NFTs",
                ],
                "deadline_days": 60,
                "confidence_score": 0.78,
                "source_urls": ["https://linea.build"],
                "analysis": "Consensys-backed L2 with active Voyage points program. "
                "Points accumulating suggests eventual token distribution.",
            },
            {
                "project_name": "Scroll",
                "token_ticker": "SCR",
                "chain": "Ethereum",
                "status": "active",
                "estimated_value_low_usd": 150,
                "estimated_value_high_usd": 2500,
                "eligibility_criteria": [
                    "Bridge assets to Scroll",
                    "Provide liquidity on Scroll DEXes",
                    "Participate in Scroll Sessions",
                ],
                "required_actions": [
                    "Bridge via Scroll native bridge",
                    "Use Skydrome, Zebra DEXes",
                    "Complete Scroll Sessions quests",
                ],
                "deadline_days": 75,
                "confidence_score": 0.72,
                "source_urls": ["https://scroll.io"],
                "analysis": "ZK-rollup with Polychain and Bainback backing. "
                "Sessions points program indicates future token distribution.",
            },
            {
                "project_name": "Berachain",
                "token_ticker": "BERA",
                "chain": "Ethereum",
                "status": "upcoming",
                "estimated_value_low_usd": 400,
                "estimated_value_high_usd": 6000,
                "eligibility_criteria": [
                    "Testnet BArtio participation",
                    "NFT holder (Bong Bears ecosystem)",
                    "Liquidity provider in BEX",
                ],
                "required_actions": [
                    "Get testnet tokens from faucet",
                    "Provide liquidity on BEX testnet",
                    "Mint and hold Bong Bears NFTs",
                ],
                "deadline_days": 120,
                "confidence_score": 0.85,
                "source_urls": ["https://berachain.com"],
                "analysis": "Novel Proof-of-Liquidity consensus. Raised $42M from Polychain. "
                "Strong community. Artio testnet live with incentive signals.",
            },
            {
                "project_name": "zkSync",
                "token_ticker": "ZK",
                "chain": "Ethereum",
                "status": "claiming",
                "estimated_value_low_usd": 200,
                "estimated_value_high_usd": 4000,
                "eligibility_criteria": [
                    "Transacted on zkSync Era mainnet",
                    "Used native bridge",
                    "Multi-month activity",
                ],
                "required_actions": [
                    "Check eligibility at claim.zksync.io",
                    "Claim tokens before deadline",
                ],
                "deadline_days": 14,
                "confidence_score": 0.98,
                "source_urls": ["https://zksync.io"],
                "analysis": "zkSync Era ZK token launched with large community allocation. "
                "Claim window still open for eligible wallets.",
            },
            {
                "project_name": "Hyperlane",
                "token_ticker": "HYPER",
                "chain": "Multi-chain",
                "status": "active",
                "estimated_value_low_usd": 100,
                "estimated_value_high_usd": 1500,
                "eligibility_criteria": [
                    "Sent cross-chain messages via Hyperlane",
                    "Deployed Hyperlane ISM contracts",
                    "Validator participation",
                ],
                "required_actions": [
                    "Bridge assets using Hyperlane",
                    "Deploy warp routes",
                    "Run a Hyperlane validator",
                ],
                "deadline_days": 60,
                "confidence_score": 0.65,
                "source_urls": ["https://hyperlane.xyz"],
                "analysis": "Interoperability protocol with $18.5M seed. "
                "Modular messaging stack with growing adoption across chains.",
            },
        ]
        return json.dumps(demos, indent=2)
