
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
});
