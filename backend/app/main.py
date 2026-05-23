"""
Airdrop Radar — FastAPI Backend
================================
AI-powered airdrop discovery and qualification platform using a multi-agent
system powered by Xiaomi MiMo LLM.

Agents:
  - Opportunity Scanner: Discovers airdrop opportunities across Web3
  - Task Planner: Creates prioritized action plans
  - Eligibility Checker: Analyzes wallet eligibility
  - Reward Estimator: Estimates potential token rewards
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .agents import (
    EligibilityCheckerAgent,
    OpportunityScannerAgent,
    RewardEstimatorAgent,
    TaskPlannerAgent,
)
from .models.schemas import (
    AgentsStatusResponse,
    AgentStatus,
    CheckEligibilityRequest,
    CheckEligibilityResponse,
    DiscoverRequest,
    DiscoverResponse,
    EstimateRewardsRequest,
    EstimateRewardsResponse,
    PlanTasksRequest,
    PlanTasksResponse,
)

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-28s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("airdrop-radar")

# ─────────────────── Agent Instances ──────────────────────────

scanner = OpportunityScannerAgent()
planner = TaskPlannerAgent()
checker = EligibilityCheckerAgent()
estimator = RewardEstimatorAgent()

_start_time = time.monotonic()


# ─────────────────── App Lifecycle ────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Airdrop Radar starting up...")
    logger.info("   Agents initialized: Scanner, Planner, Checker, Estimator")
    yield
    logger.info("👋 Airdrop Radar shutting down...")


app = FastAPI(
    title="Airdrop Radar",
    description=(
        "AI-powered airdrop discovery and qualification platform. "
        "Multi-agent system powered by Xiaomi MiMo for intelligent "
        "Web3 opportunity analysis."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────── Health Check ─────────────────────────────

@app.get("/")
async def root():
    return {
        "name": "Airdrop Radar",
        "version": "1.0.0",
        "status": "running",
        "agents": ["opportunity_scanner", "task_planner", "eligibility_checker", "reward_estimator"],
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "uptime_seconds": int(time.monotonic() - _start_time)}


# ─────────────────── Agent Status ─────────────────────────────

@app.get("/agents/status", response_model=AgentsStatusResponse)
async def get_agents_status():
    """Get status of all agents in the system."""
    agents = [
        scanner.get_status(),
        planner.get_status(),
        checker.get_status(),
        estimator.get_status(),
    ]

    all_healthy = all(a.state.value != "error" for a in agents)

    return AgentsStatusResponse(
        agents=agents,
        system_healthy=all_healthy,
        uptime_seconds=time.monotonic() - _start_time,
    )


# ─────────────────── Discover Airdrops ────────────────────────

@app.post("/discover/airdrops", response_model=DiscoverResponse)
async def discover_airdrops(request: DiscoverRequest):
    """
    Scan for airdrop opportunities across blockchain ecosystems.
    Uses the Opportunity Scanner agent powered by Xiaomi MiMo.
    """
    start = time.monotonic()
    try:
        opportunities = await scanner.scan(
            chains=request.chains,
            min_confidence=request.min_confidence,
            include_ended=request.include_ended,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return DiscoverResponse(
            opportunities=opportunities,
            total=len(opportunities),
            scan_duration_ms=elapsed_ms,
        )
    except Exception as exc:
        logger.exception("Discover endpoint failed")
        raise HTTPException(status_code=500, detail=f"Scan failed: {str(exc)}")


# ─────────────────── Plan Tasks ───────────────────────────────

@app.post("/plan/tasks", response_model=PlanTasksResponse)
async def plan_tasks(request: PlanTasksRequest):
    """
    Generate a prioritized task plan for airdrop qualification.
    Uses the Task Planner agent.
    """
    try:
        # First discover opportunities (or use specified ones)
        opportunities = await scanner.scan()
        if request.airdrop_ids:
            opportunities = [o for o in opportunities if o.id in request.airdrop_ids]

        tasks = await planner.plan(
            wallet_address=request.wallet_address,
            opportunities=opportunities,
            max_gas_budget_usd=request.max_gas_budget_usd,
        )

        total_gas = sum(t.estimated_gas_usd or 0 for t in tasks)
        total_time = sum(t.estimated_time_minutes or 0 for t in tasks)

        return PlanTasksResponse(
            tasks=tasks,
            total_estimated_gas_usd=total_gas,
            total_estimated_time_minutes=total_time,
        )
    except Exception as exc:
        logger.exception("Plan tasks endpoint failed")
        raise HTTPException(status_code=500, detail=f"Planning failed: {str(exc)}")


# ─────────────────── Check Eligibility ────────────────────────

@app.post("/check/eligibility", response_model=CheckEligibilityResponse)
async def check_eligibility(request: CheckEligibilityRequest):
    """
    Check a wallet's eligibility for airdrop opportunities.
    Uses the Eligibility Checker agent.
    """
    try:
        opportunities = await scanner.scan()
        if request.airdrop_ids:
            opportunities = [o for o in opportunities if o.id in request.airdrop_ids]

        results = await checker.check(
            wallet_address=request.wallet_address,
            opportunities=opportunities,
        )

        return CheckEligibilityResponse(
            results=results,
            wallet_address=request.wallet_address,
        )
    except Exception as exc:
        logger.exception("Eligibility check endpoint failed")
        raise HTTPException(status_code=500, detail=f"Eligibility check failed: {str(exc)}")


# ─────────────────── Estimate Rewards ─────────────────────────

@app.post("/estimate/rewards", response_model=EstimateRewardsResponse)
async def estimate_rewards(request: EstimateRewardsRequest):
    """
    Estimate potential rewards for a wallet's airdrop opportunities.
    Uses the Reward Estimator agent.
    """
    try:
        opportunities = await scanner.scan()
        if request.airdrop_ids:
            opportunities = [o for o in opportunities if o.id in request.airdrop_ids]

        # Get eligibility context
        eligibility_results = await checker.check(
            wallet_address=request.wallet_address,
            opportunities=opportunities,
        )

        estimates = await estimator.estimate(
            wallet_address=request.wallet_address,
            opportunities=opportunities,
            eligibility_results=eligibility_results,
        )

        total_low = sum(e.estimated_value_low_usd or 0 for e in estimates)
        total_high = sum(e.estimated_value_high_usd or 0 for e in estimates)

        return EstimateRewardsResponse(
            estimates=estimates,
            total_estimated_low_usd=total_low,
            total_estimated_high_usd=total_high,
            wallet_address=request.wallet_address,
        )
    except Exception as exc:
        logger.exception("Reward estimation endpoint failed")
        raise HTTPException(status_code=500, detail=f"Estimation failed: {str(exc)}")


# ─────────────────── Run Locally ──────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
