/**
 * Airdrop Radar — Frontend Application
 * Single-page dashboard for the multi-agent airdrop discovery system.
 */

const API_BASE = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
    ? `http://${window.location.hostname}:8000`
    : '';  // Same origin in production

// ─────────────────── State ───────────────────

let currentOpportunities = [];
let currentTasks = [];
let currentEligibility = [];
let currentRewards = [];

// ─────────────────── API Calls ───────────────────

async function apiCall(endpoint, body = null) {
    const options = {
        headers: { 'Content-Type': 'application/json' },
    };
    if (body) {
        options.method = 'POST';
        options.body = JSON.stringify(body);
    }
    const resp = await fetch(`${API_BASE}${endpoint}`, options);
    if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: resp.statusText }));
        throw new Error(err.detail || 'API request failed');
    }
    return resp.json();
}

// ─────────────────── Actions ───────────────────

async function discoverAirdrops() {
    const wallet = getWallet();
    showLoading('Scanning Web3 ecosystems for airdrop opportunities...');
    setAgentState('opportunity_scanner', 'running');

    try {
        const data = await apiCall('/discover/airdrops', {
            chains: ['Ethereum', 'Solana', 'Base', 'Arbitrum', 'Optimism', 'Polygon'],
            min_confidence: 0.3,
            include_ended: false,
        });

        currentOpportunities = data.opportunities;
        renderOpportunities(data);
        setAgentState('opportunity_scanner', 'completed');
    } catch (err) {
        setAgentState('opportunity_scanner', 'error');
        showError(`Discovery failed: ${err.message}`);
    } finally {
        hideLoading();
    }
}

async function planTasks() {
    const wallet = getWallet();
    if (!wallet) return;
    showLoading('Creating optimized task plan...');
    setAgentState('task_planner', 'running');

    try {
        const data = await apiCall('/plan/tasks', {
            wallet_address: wallet,
            airdrop_ids: [],
            max_gas_budget_usd: null,
        });

        currentTasks = data.tasks;
        renderTasks(data);
        setAgentState('task_planner', 'completed');
    } catch (err) {
        setAgentState('task_planner', 'error');
        showError(`Task planning failed: ${err.message}`);
    } finally {
        hideLoading();
    }
}

async function checkEligibility() {
    const wallet = getWallet();
    if (!wallet) return;
    showLoading('Checking wallet eligibility...');
    setAgentState('eligibility_checker', 'running');

    try {
        const data = await apiCall('/check/eligibility', {
            wallet_address: wallet,
            airdrop_ids: [],
        });

        currentEligibility = data.results;
        renderEligibility(data);
        setAgentState('eligibility_checker', 'completed');
    } catch (err) {
        setAgentState('eligibility_checker', 'error');
        showError(`Eligibility check failed: ${err.message}`);
    } finally {
        hideLoading();
    }
}

async function estimateRewards() {
    const wallet = getWallet();
    if (!wallet) return;
    showLoading('Estimating potential rewards...');
    setAgentState('reward_estimator', 'running');

    try {
        const data = await apiCall('/estimate/rewards', {
            wallet_address: wallet,
            airdrop_ids: [],
        });

        currentRewards = data.estimates;
        renderRewards(data);
        setAgentState('reward_estimator', 'completed');
    } catch (err) {
        setAgentState('reward_estimator', 'error');
        showError(`Reward estimation failed: ${err.message}`);
    } finally {
        hideLoading();
    }
}

async function refreshAgentStatus() {
    try {
        const data = await apiCall('/agents/status');
        for (const agent of data.agents) {
            const card = document.getElementById(`agent-${agent.name}`);
            if (card) {
                const stateEl = card.querySelector('.agent-state');
                if (stateEl) {
                    stateEl.className = `agent-state ${agent.state}`;
                    stateEl.textContent = agent.state;
                }
                card.className = `agent-card ${agent.state}`;
            }
        }
    } catch {
        // Silently fail on status check
    }
}

// ─────────────────── Rendering ───────────────────

function renderOpportunities(data) {
    const section = document.getElementById('opportunities-section');
    const list = document.getElementById('opportunities-list');
    const statsBar = document.getElementById('stats-bar');

    section.style.display = 'block';

    // Stats
    const avgConfidence = data.opportunities.length > 0
        ? (data.opportunities.reduce((s, o) => s + o.confidence_score, 0) / data.opportunities.length * 100).toFixed(0)
        : 0;
    const activeCount = data.opportunities.filter(o => o.status === 'active').length;

    statsBar.innerHTML = `
        <div class="stat-item"><div class="stat-value">${data.total}</div><div class="stat-label">Opportunities</div></div>
        <div class="stat-item"><div class="stat-value">${activeCount}</div><div class="stat-label">Active</div></div>
        <div class="stat-item"><div class="stat-value">${avgConfidence}%</div><div class="stat-label">Avg Confidence</div></div>
        <div class="stat-item"><div class="stat-value">${data.scan_duration_ms}ms</div><div class="stat-label">Scan Time</div></div>
    `;

    // Cards
    list.innerHTML = data.opportunities.map(opp => {
        const confClass = opp.confidence_score >= 0.7 ? 'high' : opp.confidence_score >= 0.4 ? 'medium' : 'low';
        const confPct = (opp.confidence_score * 100).toFixed(0);
        const valueText = opp.estimated_value_usd
            ? `$${opp.estimated_value_usd.toLocaleString()}${opp.value_range_high_usd ? ' — $' + opp.value_range_high_usd.toLocaleString() : ''}`
            : 'Unknown';
        const ticker = opp.token_ticker ? `<span class="opp-ticker">${opp.token_ticker}</span>` : '';
        const deadline = opp.deadline ? new Date(opp.deadline).toLocaleDateString() : null;

        return `
        <div class="opp-card">
            <div class="opp-header">
                <div>
                    <span class="opp-title">${esc(opp.project_name)}</span>${ticker}
                </div>
                <span class="opp-chain">${esc(opp.chain)}</span>
            </div>
            <div class="opp-badges">
                <span class="badge badge-${opp.status}">${opp.status}</span>
                ${deadline ? `<span class="badge badge-upcoming">⏰ ${deadline}</span>` : ''}
            </div>
            <div class="opp-confidence">
                <div class="confidence-bar"><div class="confidence-fill ${confClass}" style="width:${confPct}%"></div></div>
                <span class="confidence-text">${confPct}% confidence</span>
            </div>
            <div class="opp-value">${valueText}</div>
            ${opp.eligibility_criteria.length ? `
            <div class="opp-criteria">
                <h4>Eligibility Criteria</h4>
                <ul>${opp.eligibility_criteria.map(c => `<li>${esc(c)}</li>`).join('')}</ul>
            </div>` : ''}
            ${opp.required_actions.length ? `
            <div class="opp-actions">
                <h4>Required Actions</h4>
                <ul>${opp.required_actions.map(a => `<li>${esc(a)}</li>`).join('')}</ul>
            </div>` : ''}
            ${opp.raw_analysis ? `<div class="opp-analysis">💡 ${esc(opp.raw_analysis)}</div>` : ''}
        </div>`;
    }).join('');

    section.scrollIntoView({ behavior: 'smooth' });
}

function renderTasks(data) {
    const section = document.getElementById('tasks-section');
    const list = document.getElementById('tasks-list');
    const stats = document.getElementById('task-stats');

    section.style.display = 'block';

    stats.innerHTML = `
        <div class="stat-item"><div class="stat-value">${data.tasks.length}</div><div class="stat-label">Tasks</div></div>
        <div class="stat-item"><div class="stat-value">$${data.total_estimated_gas_usd.toFixed(2)}</div><div class="stat-label">Est. Gas</div></div>
        <div class="stat-item"><div class="stat-value">${data.total_estimated_time_minutes}min</div><div class="stat-label">Est. Time</div></div>
    `;

    list.innerHTML = data.tasks.map(task => `
        <div class="task-card ${task.priority}">
            <div class="task-header">
                <span class="task-title">${esc(task.title)}</span>
                <span class="task-priority ${task.priority}">${task.priority}</span>
            </div>
            <div class="task-desc">${esc(task.description)}</div>
            <div class="task-meta">
                <span>⛓️ ${esc(task.chain)}</span>
                ${task.estimated_gas_usd != null ? `<span>⛽ $${task.estimated_gas_usd.toFixed(2)}</span>` : ''}
                ${task.estimated_time_minutes != null ? `<span>⏱️ ${task.estimated_time_minutes}min</span>` : ''}
                <span>📊 ${task.status}</span>
            </div>
            ${task.action_url ? `<a href="${esc(task.action_url)}" target="_blank" class="task-action-btn">Open Action →</a>` : ''}
        </div>
    `).join('');

    section.scrollIntoView({ behavior: 'smooth' });
}

function renderEligibility(data) {
    const section = document.getElementById('eligibility-section');
    const list = document.getElementById('eligibility-list');

    section.style.display = 'block';

    list.innerHTML = data.results.map(r => {
        const statusClass = r.status.replace(/_/g, '-');
        return `
        <div class="elig-card">
            <div class="elig-header">
                <span class="elig-name">${esc(r.airdrop_name)}</span>
                <span class="badge badge-${statusClass}">${r.status.replace(/_/g, ' ')}</span>
            </div>
            ${r.met_criteria.length ? `
            <div class="elig-section">
                <h4 style="color:var(--success)">Met Criteria</h4>
                <ul class="elig-list met">${r.met_criteria.map(c => `<li>${esc(c)}</li>`).join('')}</ul>
            </div>` : ''}
            ${r.unmet_criteria.length ? `
            <div class="elig-section">
                <h4 style="color:var(--danger)">Unmet Criteria</h4>
                <ul class="elig-list unmet">${r.unmet_criteria.map(c => `<li>${esc(c)}</li>`).join('')}</ul>
            </div>` : ''}
            ${r.partial_criteria.length ? `
            <div class="elig-section">
                <h4 style="color:var(--warning)">Partially Met</h4>
                <ul class="elig-list partial">${r.partial_criteria.map(c => `<li>${esc(c)}</li>`).join('')}</ul>
            </div>` : ''}
            ${r.recommendation ? `
            <div class="elig-recommendation">
                <strong>💡 Recommendation:</strong> ${esc(r.recommendation)}
            </div>` : ''}
        </div>`;
    }).join('');

    section.scrollIntoView({ behavior: 'smooth' });
}

function renderRewards(data) {
    const section = document.getElementById('rewards-section');
    const summary = document.getElementById('rewards-summary');
    const list = document.getElementById('rewards-list');

    section.style.display = 'block';

    summary.innerHTML = `
        <div class="summary-card">
            <div class="summary-value">$${Math.round(data.total_estimated_low_usd).toLocaleString()}</div>
            <div class="summary-label">Total Est. Low</div>
        </div>
        <div class="summary-card">
            <div class="summary-value">$${Math.round(data.total_estimated_high_usd).toLocaleString()}</div>
            <div class="summary-label">Total Est. High</div>
        </div>
        <div class="summary-card">
            <div class="summary-value">${data.estimates.length}</div>
            <div class="summary-label">Opportunities</div>
        </div>
    `;

    list.innerHTML = data.estimates.map(r => {
        const tokens = r.estimated_tokens ? `${r.estimated_tokens.toLocaleString()} tokens` : '';
        const value = `$${Math.round(r.estimated_value_low_usd || 0).toLocaleString()} — $${Math.round(r.estimated_value_high_usd || 0).toLocaleString()}`;
        const confPct = (r.confidence * 100).toFixed(0);

        return `
        <div class="reward-card">
            <div class="reward-header">
                <span class="reward-name">${esc(r.airdrop_name)}</span>
                <span class="reward-value">${value}</span>
            </div>
            ${tokens ? `<div class="reward-tokens">🪙 ${tokens} (${confPct}% confidence)</div>` : ''}
            ${r.factors.length ? `
            <ul class="reward-factors">${r.factors.map(f => `<li>${esc(f)}</li>`).join('')}</ul>` : ''}
            ${r.rationale ? `<div class="reward-rationale">${esc(r.rationale)}</div>` : ''}
        </div>`;
    }).join('');

    section.scrollIntoView({ behavior: 'smooth' });
}

// ─────────────────── UI Helpers ───────────────────

function getWallet() {
    const wallet = document.getElementById('wallet-input').value.trim();
    if (!wallet) {
        document.getElementById('wallet-input').focus();
        document.getElementById('wallet-input').style.borderColor = 'var(--danger)';
        setTimeout(() => {
            document.getElementById('wallet-input').style.borderColor = '';
        }, 2000);
        return null;
    }
    return wallet;
}

function showLoading(text) {
    const overlay = document.getElementById('loading-overlay');
    const loadingText = document.getElementById('loading-text');
    loadingText.textContent = text;
    overlay.style.display = 'flex';
}

function hideLoading() {
    document.getElementById('loading-overlay').style.display = 'none';
}

function showError(msg) {
    // Simple alert for now — could be a toast
    console.error(msg);
}

function setAgentState(agentName, state) {
    const card = document.getElementById(`agent-${agentName}`);
    if (!card) return;
    const stateEl = card.querySelector('.agent-state');
    if (stateEl) {
        stateEl.className = `agent-state ${state}`;
        stateEl.textContent = state;
    }
    card.className = `agent-card ${state}`;
}

function esc(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

// ─────────────────── Init ───────────────────

document.addEventListener('DOMContentLoaded', () => {
    // Check if backend is reachable
    refreshAgentStatus();

    // Enter key on wallet input triggers discover
    document.getElementById('wallet-input').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') discoverAirdrops();
    });

    // Set a default demo wallet for easy testing
    document.getElementById('wallet-input').value = '0x742d35Cc6634C0532925a3b844Bc9e7595f2bD18';
});
