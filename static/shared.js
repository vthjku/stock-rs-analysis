
// Data Deletion Logic
function openDeleteModal() {
    const modal = document.getElementById('deleteModal');
    const dateInput = document.getElementById('deleteDateInput');
    if (dateInput) {
        // Set default to today or yesterday? 
        // Let's set it to today, user can change.
        dateInput.valueAsDate = new Date();
    }
    modal.classList.remove('hidden');
}

function closeDeleteModal() {
    const modal = document.getElementById('deleteModal');
    modal.classList.add('hidden');
}

async function deleteData() {
    const dateInput = document.getElementById('deleteDateInput');
    const marketInput = document.getElementById('deleteMarketInput');

    const date = dateInput.value;
    const market = marketInput.value;

    if (!date) {
        alert("Please select a date");
        return;
    }

    if (!confirm(`Are you sure you want to delete data for ${date}${market ? ' (' + market + ')' : ''}?`)) {
        return;
    }

    try {
        const response = await fetch('/api/delete/date', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ date, market })
        });
        const result = await response.json();

        if (result.success) {
            alert(result.message);
            closeDeleteModal();
            // Refresh logic if available
            if (typeof runScreener === 'function') {
                runScreener();
            }
        } else {
            alert("Error: " + result.message);
        }
    } catch (e) {
        console.error(e);
        alert("Failed to delete data");
    }
}

// Close modal when clicking outside
window.addEventListener('click', (e) => {
    const modal = document.getElementById('deleteModal');
    if (e.target === modal) {
        closeDeleteModal();
    }
    const graphModal = document.getElementById('graphModal');
    if (e.target === graphModal) {
        closeGraphModal();
    }
});

// ===== Signal Counts Graph =====
let signalCountsChart = null;
let graphPeriodDays = 90;

function getSignalCountsApiBase() {
    const path = window.location.pathname;
    if (path.startsWith('/us')) return '/api/us';
    if (path.startsWith('/bse')) return '/api/bse';
    return '/api';
}

function openGraphModal() {
    document.getElementById('graphModal').classList.remove('hidden');
    loadSignalCountsChart();
}

function closeGraphModal() {
    document.getElementById('graphModal').classList.add('hidden');
}

function setGraphPeriod(btn) {
    document.querySelectorAll('#graphModal .btn-filter').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    graphPeriodDays = parseInt(btn.dataset.gdays);
    loadSignalCountsChart();
}

async function loadSignalCountsChart() {
    const base = getSignalCountsApiBase();
    try {
        const response = await fetch(`${base}/signal-counts?days=${graphPeriodDays}`);
        const data = await response.json();

        const labels = data.map(d => d.date);
        const rsHighData = data.map(d => d.rs_high_count || 0);
        const rsLowData = data.map(d => d.rs_low_count || 0);
        const priceHighData = data.map(d => d.price_high_count || 0);

        const ctx = document.getElementById('signalCountsChart').getContext('2d');

        if (signalCountsChart) {
            signalCountsChart.destroy();
        }

        signalCountsChart = new Chart(ctx, {
            type: 'line',
            data: {
                labels: labels,
                datasets: [
                    {
                        label: 'RS High',
                        data: rsHighData,
                        borderColor: '#22c55e',
                        backgroundColor: 'rgba(34, 197, 94, 0.1)',
                        borderWidth: 2,
                        pointRadius: 0,
                        pointHoverRadius: 4,
                        tension: 0.3,
                        fill: true
                    },
                    {
                        label: 'RS Low',
                        data: rsLowData,
                        borderColor: '#ef4444',
                        backgroundColor: 'rgba(239, 68, 68, 0.1)',
                        borderWidth: 2,
                        pointRadius: 0,
                        pointHoverRadius: 4,
                        tension: 0.3,
                        fill: true
                    },
                    {
                        label: 'Price High',
                        data: priceHighData,
                        borderColor: '#3b82f6',
                        backgroundColor: 'rgba(59, 130, 246, 0.1)',
                        borderWidth: 2,
                        pointRadius: 0,
                        pointHoverRadius: 4,
                        tension: 0.3,
                        fill: true
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: 'index',
                    intersect: false
                },
                plugins: {
                    legend: {
                        labels: {
                            color: '#a0a0b8',
                            font: { family: 'Inter', size: 12 },
                            usePointStyle: true,
                            pointStyle: 'circle'
                        }
                    },
                    tooltip: {
                        backgroundColor: '#1e1e2e',
                        titleColor: '#e0e0f0',
                        bodyColor: '#a0a0b8',
                        borderColor: '#2a2a3e',
                        borderWidth: 1
                    }
                },
                scales: {
                    x: {
                        type: 'time',
                        time: { unit: graphPeriodDays <= 30 ? 'day' : graphPeriodDays <= 90 ? 'week' : 'month' },
                        ticks: { color: '#666', font: { size: 10 } },
                        grid: { color: 'rgba(255,255,255,0.04)' }
                    },
                    y: {
                        beginAtZero: true,
                        ticks: { color: '#666', font: { size: 10 } },
                        grid: { color: 'rgba(255,255,255,0.04)' }
                    }
                }
            }
        });
    } catch (e) {
        console.error('Failed to load signal counts:', e);
    }
}

// ===== Export Symbols =====
function exportSymbols() {
    const symbols = window._screenerSymbols;
    if (!symbols || symbols.length === 0) {
        alert('No symbols to export');
        return;
    }

    const text = symbols.join('\n');

    // Copy to clipboard
    navigator.clipboard.writeText(text).then(() => {
        // Also trigger CSV download
        const blob = new Blob([text], { type: 'text/csv' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `screener_symbols_${new Date().toISOString().slice(0, 10)}.csv`;
        a.click();
        URL.revokeObjectURL(url);

        // Visual feedback
        const btn = document.querySelector('[onclick="exportSymbols()"]');
        if (btn) {
            const orig = btn.innerHTML;
            btn.innerHTML = '✅ Copied & Downloaded!';
            btn.style.color = '#22c55e';
            setTimeout(() => { btn.innerHTML = orig; btn.style.color = ''; }, 2000);
        }
    }).catch(() => {
        // Fallback: just download
        const blob = new Blob([text], { type: 'text/csv' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `screener_symbols_${new Date().toISOString().slice(0, 10)}.csv`;
        a.click();
        URL.revokeObjectURL(url);
    });
}
