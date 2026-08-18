/* ========================================
   Stock RS Analysis - Frontend App
   ======================================== */

// ===== State =====
let allSymbols = [];
let currentSymbol = null;
let currentStockData = [];
let currentPage = 1;
const PAGE_SIZE = 50;
let chartPeriodDays = 365;
let priceChart = null;
let rsChart = null;
let volumeChart = null;
let loadingPollInterval = null;

// ===== Init =====
document.addEventListener('DOMContentLoaded', () => {
    loadStats();
    loadSymbolsList();
});

// ===== API Helpers =====
async function api(url, options = {}) {
    const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json' },
        ...options
    });
    return res.json();
}

// ===== Stats =====
async function loadStats() {
    try {
        const stats = await api('/api/stats');
        document.getElementById('statStocks').textContent = `${stats.stock_count} stocks`;
        if (stats.date_range?.min_date && stats.date_range?.max_date) {
            document.getElementById('statRange').textContent =
                `${formatDate(stats.date_range.min_date)} — ${formatDate(stats.date_range.max_date)}`;
        }
        // If there are stocks, hide welcome and keep content
        if (stats.stock_count > 0) {
            // ready for use
        }
    } catch (e) {
        console.error('Failed to load stats:', e);
    }
}

// ===== Symbols List =====
async function loadSymbolsList() {
    try {
        allSymbols = await api('/api/symbols');
    } catch (e) {
        console.error('Failed to load symbols:', e);
    }
}

// ===== Search =====
function searchSymbols(query) {
    const container = document.getElementById('searchResults');
    if (!query || query.length < 1) {
        container.innerHTML = '';
        return;
    }

    const q = query.toUpperCase();
    const matches = allSymbols
        .filter(s => s.symbol.toUpperCase().includes(q) || (s.name && s.name.toUpperCase().includes(q)))
        .slice(0, 15);

    container.innerHTML = matches.map(s =>
        `<div class="search-item" onclick="loadStock('${s.symbol}')">
            <strong>${highlightMatch(s.symbol, q)}</strong>
            ${s.name ? ` — ${s.name}` : ''}
        </div>`
    ).join('');
}

function highlightMatch(text, query) {
    const idx = text.toUpperCase().indexOf(query);
    if (idx < 0) return text;
    return text.slice(0, idx) +
        `<span style="color:var(--accent-primary)">${text.slice(idx, idx + query.length)}</span>` +
        text.slice(idx + query.length);
}

// ===== Screener =====
let activeFilter = 'rs_high';

function setFilter(btn) {
    if (btn.classList.contains('active')) {
        btn.classList.remove('active');
        activeFilter = null;
    } else {
        document.querySelectorAll('.screener-panel .btn-filter').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        activeFilter = btn.dataset.type;
    }
}

function updateDaysLabel(input) {
    document.getElementById('daysLabel').textContent = input.value;
}

async function runScreener() {
    const days = document.getElementById('daysRange').value;
    const volChange = document.getElementById('volChangeInput').value;
    const priceChange = document.getElementById('priceChangeInput').value;
    const interval = document.getElementById('intervalInput').value;
    const container = document.getElementById('resultsList');
    const countBadge = document.getElementById('resultCount');
    const title = document.getElementById('resultsTitle');

    container.innerHTML = '<div class="empty-state loading-pulse"><p>Loading...</p></div>';

    try {
        let url = `/api/screener?days=${days}`;
        if (activeFilter) url += `&type=${activeFilter}`;
        if (volChange) url += `&vol_change=${volChange}`;
        if (priceChange) url += `&price_change=${priceChange}`;
        if (interval) url += `&interval=${interval}`;
        const results = await api(url);

        // Group by symbol — show unique symbols with latest signal
        const symbolMap = new Map();
        results.forEach(r => {
            if (!symbolMap.has(r.symbol)) {
                symbolMap.set(r.symbol, r);
            }
        });

        const unique = Array.from(symbolMap.values());
        countBadge.textContent = unique.length;

        const typeLabels = { rs_high: 'RS New Highs', rs_low: 'RS New Lows', price_high: 'Price New Highs' };
        title.textContent = typeLabels[activeFilter] || 'Results';

        if (unique.length === 0) {
            container.innerHTML = '<div class="empty-state"><p>No stocks match this filter</p></div>';
            return;
        }

        container.innerHTML = unique.map(r => {
            const volPct = r.vol_change_pct != null ? r.vol_change_pct.toFixed(1) : null;
            const pricePct = r.price_change_pct != null ? r.price_change_pct.toFixed(1) : null;
            const changeInfo = [];
            if (volPct !== null) changeInfo.push(`<span style="font-weight:700;color:${volPct >= 0 ? '#22c55e' : '#ef4444'}">Vol: ${volPct > 0 ? '+' : ''}${volPct}%</span>`);
            if (pricePct !== null) changeInfo.push(`<span style="font-weight:700;color:${pricePct >= 0 ? '#3b82f6' : '#ef4444'}">Price: ${pricePct > 0 ? '+' : ''}${pricePct}%</span>`);
            const changeStr = changeInfo.length ? changeInfo.join(' · ') : '';
            return `<div class="result-item" onclick="loadStock('${r.symbol}')" data-symbol="${r.symbol}">
                <div>
                    <div class="result-symbol">${r.symbol.replace('.NS', '')}</div>
                    <div class="result-date">${formatDate(r.date)}</div>
                    ${changeStr ? `<div style="font-size:0.7rem;margin-top:2px">${changeStr}</div>` : ''}
                </div>
                <div style="text-align:right">
                    <div class="result-price">₹${Number(r.close).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</div>
                    <div style="font-size:0.7rem;color:var(--text-muted)">RS: ${r.rs_line} ${r.rs_high_count ? `<span style="color:var(--green);font-weight:600">⬆${r.rs_high_count}</span>` : ''}</div>
                </div>
            </div>`;
        }).join('');

        // Store symbols for export
        window._screenerSymbols = unique.map(r => r.symbol.replace('.NS', ''));

    } catch (e) {
        container.innerHTML = '<div class="empty-state"><p>Error loading results</p></div>';
        console.error(e);
    }
}

// ===== Stock Detail =====
async function loadStock(symbol) {
    currentSymbol = symbol;

    // Update result active state
    document.querySelectorAll('.result-item').forEach(item => {
        item.classList.toggle('active', item.dataset.symbol === symbol);
    });

    // Show detail, hide welcome
    document.getElementById('welcomeState').classList.add('hidden');
    const detail = document.getElementById('stockDetail');
    detail.classList.remove('hidden');

    // Set header
    document.getElementById('detailSymbol').textContent = symbol.replace('.NS', '');
    const sym = allSymbols.find(s => s.symbol === symbol);
    document.getElementById('detailName').textContent = sym?.name || symbol;

    try {
        currentStockData = await api(`/api/stock/${encodeURIComponent(symbol)}`);

        if (currentStockData.length === 0) {
            document.getElementById('detailClose').textContent = '—';
            document.getElementById('detailRS').textContent = '—';
            document.getElementById('detailSignal').textContent = '—';
            return;
        }

        // Latest values
        const latest = currentStockData[currentStockData.length - 1];
        document.getElementById('detailClose').textContent =
            `₹${Number(latest.close).toLocaleString('en-IN', { minimumFractionDigits: 2 })}`;
        document.getElementById('detailRS').textContent = latest.rs_line;

        let signal = '—';
        let signalColor = 'var(--text-secondary)';
        if (latest.rs_new_high) { signal = '▲ RS New High'; signalColor = 'var(--green)'; }
        else if (latest.rs_new_low) { signal = '▼ RS New Low'; signalColor = 'var(--red)'; }
        else if (latest.price_new_high) { signal = '▲ Price High'; signalColor = 'var(--yellow)'; }
        const signalEl = document.getElementById('detailSignal');
        signalEl.textContent = signal;
        signalEl.style.color = signalColor;

        // Render charts & table
        renderCharts();
        currentPage = 1;
        renderTable();

    } catch (e) {
        console.error('Failed to load stock data:', e);
    }
}

// ===== Chart Period =====
function setChartPeriod(btn) {
    document.querySelectorAll('.chart-controls .btn-filter').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    chartPeriodDays = parseInt(btn.dataset.period);
    renderCharts();
}

function getFilteredData() {
    if (chartPeriodDays === 0) return currentStockData;
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - chartPeriodDays);
    const cutoffStr = cutoff.toISOString().split('T')[0];
    return currentStockData.filter(d => d.date >= cutoffStr);
}

// ===== Charts =====
function renderCharts() {
    const data = getFilteredData();
    if (data.length === 0) return;

    const labels = data.map(d => d.date);
    const closes = data.map(d => d.close);
    const rsValues = data.map(d => d.rs_line);

    // RS new high / low markers
    const rsHighPoints = data.map(d => d.rs_new_high ? d.rs_line : null);
    const rsLowPoints = data.map(d => d.rs_new_low ? d.rs_line : null);
    const priceHighPoints = data.map(d => d.price_new_high ? d.close : null);

    // Destroy existing charts
    if (priceChart) priceChart.destroy();
    if (rsChart) rsChart.destroy();
    if (volumeChart) volumeChart.destroy();

    const chartDefaults = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
            legend: { display: false },
            tooltip: {
                backgroundColor: '#1e1e2a',
                borderColor: '#2a2a3a',
                borderWidth: 1,
                titleColor: '#e8e8f0',
                bodyColor: '#9898b0',
                padding: 10,
                displayColors: false,
                titleFont: { family: 'Inter', size: 12 },
                bodyFont: { family: 'Inter', size: 11 }
            }
        },
        scales: {
            x: {
                type: 'time',
                time: { unit: chartPeriodDays <= 180 ? 'week' : 'month' },
                grid: { color: 'rgba(255,255,255,0.03)', drawBorder: false },
                ticks: { color: '#6868808', font: { family: 'Inter', size: 10 }, maxTicksLimit: 10 }
            },
            y: {
                grid: { color: 'rgba(255,255,255,0.03)', drawBorder: false },
                ticks: { color: '#6868808', font: { family: 'Inter', size: 10 } }
            }
        }
    };

    // Price chart
    priceChart = new Chart(document.getElementById('priceChart'), {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: 'Close Price',
                    data: closes,
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99, 102, 241, 0.05)',
                    borderWidth: 1.5,
                    fill: true,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    tension: 0.1
                },
                {
                    label: 'Price New High',
                    data: priceHighPoints,
                    borderColor: 'transparent',
                    backgroundColor: '#eab308',
                    pointRadius: 4,
                    pointStyle: 'triangle',
                    showLine: false
                }
            ]
        },
        options: {
            ...chartDefaults,
            plugins: {
                ...chartDefaults.plugins,
                tooltip: {
                    ...chartDefaults.plugins.tooltip,
                    callbacks: {
                        label: ctx => {
                            if (ctx.datasetIndex === 0)
                                return `Close: ₹${ctx.parsed.y?.toFixed(2)}`;
                            return `Price New High`;
                        }
                    }
                }
            }
        }
    });

    // RS Line chart
    rsChart = new Chart(document.getElementById('rsChart'), {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: 'RS Line',
                    data: rsValues,
                    borderColor: '#a855f7',
                    backgroundColor: 'rgba(168, 85, 247, 0.05)',
                    borderWidth: 1.5,
                    fill: true,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    tension: 0.1
                },
                {
                    label: 'RS New High',
                    data: rsHighPoints,
                    borderColor: 'transparent',
                    backgroundColor: '#22c55e',
                    pointRadius: 4,
                    pointStyle: 'triangle',
                    showLine: false
                },
                {
                    label: 'RS New Low',
                    data: rsLowPoints,
                    borderColor: 'transparent',
                    backgroundColor: '#ef4444',
                    pointRadius: 4,
                    pointStyle: 'rectRot',
                    showLine: false
                }
            ]
        },
        options: {
            ...chartDefaults,
            plugins: {
                ...chartDefaults.plugins,
                tooltip: {
                    ...chartDefaults.plugins.tooltip,
                    callbacks: {
                        label: ctx => {
                            if (ctx.datasetIndex === 0)
                                return `RS Line: ${ctx.parsed.y?.toFixed(2)}`;
                            if (ctx.datasetIndex === 1) return 'RS New High';
                            return 'RS New Low';
                        }
                    }
                }
            }
        }
    });

    // Volume chart
    const volumes = data.map(d => d.volume);
    const volumeColors = data.map((d, i) => {
        if (i === 0) return 'rgba(99, 102, 241, 0.5)';
        return d.close >= data[i - 1].close
            ? 'rgba(34, 197, 94, 0.5)'
            : 'rgba(239, 68, 68, 0.5)';
    });
    const volumeBorders = data.map((d, i) => {
        if (i === 0) return '#6366f1';
        return d.close >= data[i - 1].close ? '#22c55e' : '#ef4444';
    });

    volumeChart = new Chart(document.getElementById('volumeChart'), {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Volume',
                data: volumes,
                backgroundColor: volumeColors,
                borderColor: volumeBorders,
                borderWidth: 1,
                borderRadius: 1
            }]
        },
        options: {
            ...chartDefaults,
            plugins: {
                ...chartDefaults.plugins,
                tooltip: {
                    ...chartDefaults.plugins.tooltip,
                    callbacks: {
                        label: ctx => `Volume: ${Number(ctx.parsed.y).toLocaleString('en-IN')}`
                    }
                }
            },
            scales: {
                ...chartDefaults.scales,
                y: {
                    ...chartDefaults.scales.y,
                    ticks: {
                        ...chartDefaults.scales.y.ticks,
                        callback: val => {
                            if (val >= 1e7) return (val / 1e7).toFixed(1) + 'Cr';
                            if (val >= 1e5) return (val / 1e5).toFixed(1) + 'L';
                            if (val >= 1e3) return (val / 1e3).toFixed(0) + 'K';
                            return val;
                        }
                    }
                }
            }
        }
    });
}

// ===== Data Table =====
function renderTable() {
    const reversed = [...currentStockData].reverse(); // newest first
    const total = reversed.length;
    const totalPages = Math.ceil(total / PAGE_SIZE);
    const start = (currentPage - 1) * PAGE_SIZE;
    const page = reversed.slice(start, start + PAGE_SIZE);

    document.getElementById('tableRowCount').textContent = `${total} rows`;

    const tbody = document.getElementById('dataTableBody');
    tbody.innerHTML = page.map(d =>
        `<tr>
            <td>${formatDate(d.date)}</td>
            <td>${d.open?.toFixed(2)}</td>
            <td>${d.high?.toFixed(2)}</td>
            <td>${d.low?.toFixed(2)}</td>
            <td>${d.close?.toFixed(2)}</td>
            <td>${Number(d.volume).toLocaleString('en-IN')}</td>
            <td>${d.rs_line?.toFixed(2)}</td>
            <td class="${d.rs_new_high ? 'flag-true' : 'flag-false'}">${d.rs_new_high ? '✓' : '—'}</td>
            <td class="${d.price_new_high ? 'flag-true' : 'flag-false'}">${d.price_new_high ? '✓' : '—'}</td>
            <td class="${d.rs_new_low ? 'flag-true' : 'flag-false'}">${d.rs_new_low ? '✓' : '—'}</td>
        </tr>`
    ).join('');

    // Pagination
    const pag = document.getElementById('pagination');
    if (totalPages <= 1) {
        pag.innerHTML = '';
        return;
    }

    let buttons = '';
    if (currentPage > 1) {
        buttons += `<button onclick="goToPage(${currentPage - 1})">‹ Prev</button>`;
    }

    const maxButtons = 7;
    let startPage = Math.max(1, currentPage - 3);
    let endPage = Math.min(totalPages, startPage + maxButtons - 1);
    startPage = Math.max(1, endPage - maxButtons + 1);

    for (let i = startPage; i <= endPage; i++) {
        buttons += `<button class="${i === currentPage ? 'active' : ''}" onclick="goToPage(${i})">${i}</button>`;
    }

    if (currentPage < totalPages) {
        buttons += `<button onclick="goToPage(${currentPage + 1})">Next ›</button>`;
    }

    pag.innerHTML = buttons;
}

function goToPage(page) {
    currentPage = page;
    renderTable();
}

// ===== Load Data Modal =====
function openLoadModal() {
    document.getElementById('loadModal').classList.remove('hidden');
}

function closeLoadModal() {
    document.getElementById('loadModal').classList.add('hidden');
}

async function startLoading() {
    const maxStocksInput = document.getElementById('maxStocksInput').value;
    const specificInput = document.getElementById('specificSymbols').value;

    const body = {};
    if (specificInput.trim()) {
        body.symbols = specificInput.split(',').map(s => s.trim()).filter(Boolean);
    } else if (maxStocksInput) {
        body.max_stocks = parseInt(maxStocksInput);
    }

    closeLoadModal();

    try {
        const result = await api('/api/load', {
            method: 'POST',
            body: JSON.stringify(body)
        });

        if (result.success) {
            showProgress();
        } else {
            alert(result.message);
        }
    } catch (e) {
        alert('Failed to start loading');
        console.error(e);
    }
}

// ===== Loading Progress =====
function showProgress() {
    const bar = document.getElementById('progressBar');
    bar.classList.remove('hidden');

    loadingPollInterval = setInterval(pollProgress, 1500);
}

async function pollProgress() {
    try {
        const state = await api('/api/loading-status');

        const text = document.getElementById('progressText');
        const percent = document.getElementById('progressPercent');
        const fill = document.getElementById('progressFill');

        if (!state.is_loading && state.completed > 0) {
            // Done
            text.textContent = `Completed! ${state.completed}/${state.total} stocks loaded.`;
            percent.textContent = '100%';
            fill.style.width = '100%';

            clearInterval(loadingPollInterval);
            loadingPollInterval = null;

            // Refresh data
            await loadStats();
            await loadSymbolsList();

            // Auto-hide after 3s
            setTimeout(() => {
                document.getElementById('progressBar').classList.add('hidden');
            }, 3000);
            return;
        }

        if (!state.is_loading) {
            clearInterval(loadingPollInterval);
            document.getElementById('progressBar').classList.add('hidden');
            return;
        }

        const pct = state.total > 0 ? Math.round((state.completed / state.total) * 100) : 0;
        text.textContent = `Loading ${state.current_symbol}... (${state.completed}/${state.total})`;
        percent.textContent = `${pct}%`;
        fill.style.width = `${pct}%`;

    } catch (e) {
        console.error('Failed to poll progress:', e);
    }
}

// ===== Manual Update =====
async function triggerUpdate() {
    try {
        const result = await api('/api/update', {
            method: 'POST',
            body: JSON.stringify({})
        });

        if (result.success) {
            showProgress();
        } else {
            alert(result.message);
        }
    } catch (e) {
        alert('Failed to start update');
        console.error(e);
    }
}

// ===== Utilities =====
function formatDate(dateStr) {
    if (!dateStr) return '—';
    const d = new Date(dateStr);
    return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}
