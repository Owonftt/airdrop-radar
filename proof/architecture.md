# Architecture — Airdrop Radar

## System Overview

Airdrop Radar is a multi-agent system for Web3 airdrop discovery and qualification. The architecture separates concerns across four specialized agents, each responsible for a distinct phase of the airdrop lifecycle.

## Agent Architecture

### 1. Opportunity Scanner Agent
- **Purpose**: Discover airdrop opportunities across blockchain ecosystems
- **Input**: Chain list, confidence threshold, include_ended flag
- **Output**: List of `AirdropOpportunity` objects
- **LLM Strategy**: System prompt defines Web3 analysis framework; user prompt specifies chains and thresholds
- **Fallback**: 8 realistic pre-built opportunities covering major protocols

### 2. Task Planner Agent
- **Purpose**: Create prioritized action plans for airdrop qualification
- **Input**: Wallet address, opportunity list, gas budget
- **Output**: List of `TaskItem` objects sorted by priority
- **LLM Strategy**: Optimization prompt considering gas efficiency, deadline urgency, and value/gas ratio
- **Fallback**: 7 realistic tasks covering testnet, DeFi, and bridge actions

### 3. Eligibility Checker Agent
- **Purpose**: Analyze wallet eligibility against airdrop criteria
- **Input**: Wallet address, opportunity list
- **Output**: List of `EligibilityResult` objects
- **LLM Strategy**: Wallet analysis prompt inferring characteristics from address format and patterns
- **Fallback**: 7 results with wallet-hash-based deterministic variation

### 4. Reward Estimator Agent
- **Purpose**: Estimate potential token rewards and USD values
- **Input**: Wallet address, opportunities, eligibility results
- **Output**: List of `RewardEstimate` objects with value ranges
- **LLM Strategy**: Historical airdrop data analysis prompt with comparable precedents
- **Fallback**: 7 estimates with detailed factors and rationale

## Data Flow

```
User Request → FastAPI Router → Agent Pipeline → LLM → Structured Response → Pydantic Validation → JSON Response
```

Each endpoint can optionally chain agents:
- `/discover/airdrops` → Scanner only
- `/plan/tasks` → Scanner → Planner
- `/check/eligibility` → Scanner → Checker
- `/estimate/rewards` → Scanner → Checker → Estimator

## Design Decisions

1. **Agent independence**: Each agent can run standalone or in a pipeline
2. **Graceful degradation**: All agents have demo fallback when no API key is configured
3. **Structured output**: JSON-only LLM responses with Pydantic validation
4. **Async throughout**: Full async/await for concurrent agent execution
5. **Stateless**: Each request is self-contained (agents maintain only telemetry state)
