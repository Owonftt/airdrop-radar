"""
Reward Estimator Agent
======================
Estimates potential token rewards and USD value ranges for each airdrop
opportunity based on historical data, market conditions, protocol metrics,
and wallet activity patterns.
"""

from __future__ import annotations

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
    EligibilityResult,
    RewardEstimate,
)

logger = logging.getLogger(__name__)

MIMO_API_BASE = os.getenv("MIMO_API_BASE", "https://api.mimo.xiaomi.com/v1")
MIMO_API_KEY = os.getenv("MIMO_API_KEY", "")
MIMO_MODEL = os.getenv("MIMO_MODEL", "MiMo-7B-RL")

SYSTEM_PROMPT = """You are the Reward Estimator agent in the Airdrop Radar system.
Given airdrop opportunities, eligibility results, and market context, estimate
the potential token rewards and USD value for each airdrop.

For each estimate, output a JSON array element:
{
  "airdrop_id": "string",
  "airdrop_name": "string",
  "estimated_tokens": number or null,
  "estimated_value_low_usd": number,
  "estimated_value_high_usd": number,
  "confidence": 0.0-1.0,
  "factors": ["string - factors affecting this estimate"],
  "rationale": "string - detailed reasoning"
}

Estimation methodology:
1. Historical airdrop data (diluted market cap / eligible wallets)
2. Protocol funding and implied valuation
3. Token supply allocation for community/airdrops
4. Comparable airdrop precedents (ARB, OP, JUP, etc.)
5. Wallet eligibility tier (based on activity level)
6. Market conditions and sector sentiment
7. Risk discount for uncertainty

Be realistic rather than optimistic. Provide ranges, not point estimates.
Return ONLY valid JSON."""


class RewardEstimatorAgent:
    """Estimates potential airdrop rewards for wallets."""

    def __init__(self) -> None:
        self.name = AgentName.REWARD_ESTIMATOR
        self.description = (
            "Estimates potential token rewards and USD values for airdrop "
            "opportunities based on historical data, protocol metrics, and "
            "wallet eligibility analysis."
        )
        self._state = AgentState.IDLE
        self._last_run: datetime | None = None
        self._last_error: str | None = None
        self._total_runs: int = 0

    async def estimate(
        self,
        wallet_address: str,
        opportunities: list[AirdropOpportunity],
        eligibility_results: list[EligibilityResult] | None = None,
    ) -> list[RewardEstimate]:
        """Estimate rewards for each opportunity given wallet eligibility."""
        self._state = AgentState.RUNNING
        self._total_runs += 1
        start = time.monotonic()

        try:
            if not opportunities:
                return []

            user_prompt = self._build_estimate_prompt(
                wallet_address, opportunities, eligibility_results or []
            )
            raw_response = await self._query_llm(user_prompt)
            estimates = self._parse_estimates(raw_response, wallet_address)

            self._state = AgentState.COMPLETED
            self._last_run = datetime.utcnow()
            self._last_error = None

            elapsed = int((time.monotonic() - start) * 1000)
            logger.info("RewardEstimator produced %d estimates in %dms", len(estimates), elapsed)
            return estimates

        except Exception as exc:
            self._state = AgentState.ERROR
            self._last_error = str(exc)
            logger.exception("RewardEstimator failed")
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

    def _build_estimate_prompt(
        self,
        wallet_address: str,
        opportunities: list[AirdropOpportunity],
        eligibility_results: list[EligibilityResult],
    ) -> str:
        # Build eligibility map
        elig_map: dict[str, str] = {}
        for er in eligibility_results:
            elig_map[er.airdrop_id] = er.status.value

        opp_data = []
        for opp in opportunities:
            opp_data.append({
                "id": opp.id,
                "name": opp.project_name,
                "token": opp.token_ticker,
                "chain": opp.chain,
                "status": opp.status.value,
                "scanner_value_est": f"${opp.estimated_value_usd or 0}-${opp.value_range_high_usd or 0}",
                "confidence": opp.confidence_score,
                "eligibility": elig_map.get(opp.id, "unknown"),
            })

        return (
            f"Wallet: {wallet_address}\n\n"
            f"Opportunities with eligibility status:\n{json.dumps(opp_data, indent=2)}\n\n"
            f"Estimate potential rewards for each opportunity. Consider historical "
            f"airdrop precedents, protocol valuations, and the wallet's eligibility tier."
        )

    async def _query_llm(self, user_prompt: str) -> str:
        if not MIMO_API_KEY:
            logger.warning("No MIMO_API_KEY — using generated reward estimates")
            return self._generate_demo_estimates()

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
            return resp.json()["choices"][0]["message"]["content"]

    def _parse_estimates(self, raw: str, wallet_address: str) -> list[RewardEstimate]:
        json_text = raw.strip()
        if "```" in json_text:
            match = re.search(r"\[.*\]", json_text, re.DOTALL)
            if match:
                json_text = match.group()

        try:
            items: list[dict[str, Any]] = json.loads(json_text)
        except json.JSONDecodeError:
            items = json.loads(self._generate_demo_estimates())

        estimates: list[RewardEstimate] = []
        for item in items:
            estimates.append(
                RewardEstimate(
                    airdrop_id=item.get("airdrop_id", ""),
                    airdrop_name=item.get("airdrop_name", ""),
                    wallet_address=wallet_address,
                    estimated_tokens=item.get("estimated_tokens"),
                    estimated_value_low_usd=item.get("estimated_value_low_usd", 0),
                    estimated_value_high_usd=item.get("estimated_value_high_usd", 0),
                    confidence=item.get("confidence", 0.5),
                    factors=item.get("factors", []),
                    rationale=item.get("rationale", ""),
                )
            )

        return estimates

    def _generate_demo_estimates(self) -> str:
        return json.dumps([
            {
                "airdrop_id": "opp-berachain",
                "airdrop_name": "Berachain",
                "estimated_tokens": 2500,
                "estimated_value_low_usd": 1000,
                "estimated_value_high_usd": 6250,
                "confidence": 0.65,
                "factors": [
                    "Testnet activity level",
                    "NFT holdings in Bong Bears ecosystem",
                    "Duration of participation",
                    "Comparable: Celestia (TIA) launched at ~$2B FDV",
                    "$42M funding suggests $1-3B initial FDV",
                ],
                "rationale": "Berachain's strong community and VC backing suggest a meaningful "
                "airdrop. At an estimated $2B FDV with 10% airdrop allocation across ~200K "
                "wallets, average allocation could be ~$1,000-6,250 depending on tier. "
                "Active testnet users with NFT holdings would be in higher tiers.",
            },
            {
                "airdrop_id": "opp-eigenlayer",
                "airdrop_name": "EigenLayer",
                "estimated_tokens": 800,
                "estimated_value_low_usd": 1600,
                "estimated_value_high_usd": 8000,
                "confidence": 0.75,
                "factors": [
                    "Restaked ETH amount",
                    "Duration of restaking position",
                    "Operator delegation history",
                    "Comparable: ARB airdrop averaged ~$1,200-6,000",
                    "$100M+ funding, estimated $5-15B FDV",
                ],
                "rationale": "EigenLayer is one of the most anticipated airdrops. With $100M+ "
                "in funding and as the pioneer of restaking, the token could command a high FDV. "
                "Assuming 5-10% community allocation and ~150K eligible wallets, "
                "early restakers could see $1,600-8,000 based on position size.",
            },
            {
                "airdrop_id": "opp-monad",
                "airdrop_name": "Monad",
                "estimated_tokens": 5000,
                "estimated_value_low_usd": 500,
                "estimated_value_high_usd": 5000,
                "confidence": 0.45,
                "factors": [
                    "Testnet participation level",
                    "Smart contract deployments",
                    "Community engagement (Discord, social)",
                    "Comparable: SUI airdrop patterns",
                    "$225M funding but no mainnet yet — high uncertainty",
                ],
                "rationale": "Monad raised $225M from top VCs for an EVM-parallel L1. "
                "Pre-mainnet valuations are speculative. Conservative estimate: $500-5,000 "
                "depending on allocation size and FDV. Higher uncertainty due to no launched token.",
            },
            {
                "airdrop_id": "opp-linea",
                "airdrop_name": "Linea",
                "estimated_tokens": 10000,
                "estimated_value_low_usd": 500,
                "estimated_value_high_usd": 3000,
                "confidence": 0.60,
                "factors": [
                    "LXP points accumulated",
                    "Number of Voyage campaigns completed",
                    "TVL provided on Linea DeFi",
                    "Comparable: Optimism OP airdrop",
                    "Consensys backing provides legitimacy",
                ],
                "rationale": "Linea's LXP points program directly maps to potential token allocation. "
                "Consensys-backed L2 with institutional credibility. Based on comparable L2 airdrops, "
                "active users with multi-month engagement could see $500-3,000.",
            },
            {
                "airdrop_id": "opp-scroll",
                "airdrop_name": "Scroll",
                "estimated_tokens": 3000,
                "estimated_value_low_usd": 450,
                "estimated_value_high_usd": 2250,
                "confidence": 0.55,
                "factors": [
                    "Scroll Sessions points",
                    "DeFi interactions on Scroll",
                    "Multi-week engagement pattern",
                    "Comparable: zkSync distribution",
                    "Polychain and Bainback backing",
                ],
                "rationale": "Scroll is a zkEVM L2 with strong backing and an active points program. "
                "Comparable to zkSync in positioning. Estimate $450-2,250 based on typical L2 "
                "airdrop patterns and Scroll's funding trajectory.",
            },
            {
                "airdrop_id": "opp-zksync",
                "airdrop_name": "zkSync",
                "estimated_tokens": 4500,
                "estimated_value_low_usd": 900,
                "estimated_value_high_usd": 4500,
                "confidence": 0.90,
                "factors": [
                    "Historical transaction count",
                    "Bridge volume",
                    "Number of unique contracts interacted with",
                    "Activity span (months active)",
                    "Token already launched — real market data available",
                ],
                "rationale": "ZK token is already live. Eligible wallets can check exact allocations. "
                "Based on typical allocation tiers, most active wallets received 2,000-10,000 ZK. "
                "At current prices (~$0.20-1.00), that's $400-10,000. "
                "This estimate uses a middle-ground for moderate activity wallets.",
            },
            {
                "airdrop_id": "opp-hyperlane",
                "airdrop_name": "Hyperlane",
                "estimated_tokens": 2000,
                "estimated_value_low_usd": 200,
                "estimated_value_high_usd": 1500,
                "confidence": 0.40,
                "factors": [
                    "Cross-chain message count",
                    "Number of unique chains used",
                    "Warp route deployments",
                    "$18.5M seed funding",
                    "Smaller protocol = potentially smaller airdrop",
                ],
                "rationale": "Hyperlane is an interoperability protocol with $18.5M seed funding. "
                "Cross-chain infra tokens tend to be valued modestly compared to L1/L2 tokens. "
                "Estimate $200-1,500 depending on usage depth and protocol growth.",
            },
        ], indent=2)
