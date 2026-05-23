# Proof of Work — Airdrop Radar

This directory contains documentation proving the architecture, design decisions, and resource estimates for the Airdrop Radar multi-agent system.

## Contents

- [architecture.md](architecture.md) — Detailed system architecture and agent design
- [token_consumption_estimate.md](token_consumption_estimate.md) — LLM token usage analysis per endpoint

## Summary

Airdrop Radar is a multi-agent AI system built with:
- **4 specialized agents** (Opportunity Scanner, Task Planner, Eligibility Checker, Reward Estimator)
- **FastAPI backend** with REST API
- **Xiaomi MiMo** as the underlying LLM
- **Single-page dashboard** frontend

Each agent uses domain-specific prompts to perform specialized analysis, with structured JSON output validated by Pydantic models.
