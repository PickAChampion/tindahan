document.addEventListener("DOMContentLoaded", function () {
    const startInput = document.getElementById("start-date");
    const endInput = document.getElementById("end-date");
    const runBtn = document.getElementById("run-report-btn");
    const summaryCards = document.getElementById("summary-cards");

    // On page load, run the report for all available data
    runReport();

    runBtn.addEventListener("click", () => {
        runReport();
    });

    async function runReport() {
        const startDate = startInput.value;  // 'YYYY-MM-DD' or ''
        const endDate = endInput.value;      // 'YYYY-MM-DD' or ''

        try {
            const params = new URLSearchParams();
            if (startDate) params.append("start", startDate);
            if (endDate) params.append("end", endDate);

            const url =
                params.toString().length > 0
                    ? `/api/financial-report?${params.toString()}`
                    : `/api/financial-report`;

            const response = await fetch(url);

            if (!response.ok) {
                throw new Error("Failed to fetch financial data");
            }

            // API returns: { revenue, cogs, profit, margin }
            const data = await response.json();

            renderSummary(data);

        } catch (err) {
            console.error(err);

            summaryCards.innerHTML = `
                <div class="stat-card placeholder-card">
                    <p>There was an error loading data from the server.</p>
                </div>
            `;
        }
    }

    function renderSummary(data) {
        // Fallback to 0 if data is missing
        const totalRevenue = data.revenue || 0;
        const totalExpenses = data.cogs || 0; // "COGS" here represents Total Expenses
        const netProfit = data.profit || 0;
        const marginPct = data.margin || 0;

        summaryCards.innerHTML = `
            <div class="stat-card">
                <i class="fas fa-coins stat-icon" style="color: #007bff;"></i>
                <div class="stat-label">Total Revenue</div>
                <p class="stat-value">₱${formatNumber(totalRevenue)}</p>
                <div class="stat-subtext">Total Sales</div>
            </div>
            
            <div class="stat-card">
                <i class="fas fa-wallet stat-icon" style="color: #dc3545;"></i>
                <div class="stat-label">Total Expenses</div>
                <p class="stat-value">₱${formatNumber(totalExpenses)}</p>
                <div class="stat-subtext">Operational Costs</div>
            </div>
            
            <div class="stat-card">
                <i class="fas fa-chart-line stat-icon" style="color: ${netProfit >= 0 ? '#28a745' : '#dc3545'};"></i>
                <div class="stat-label">Net Profit</div>
                <p class="stat-value" style="color: ${netProfit >= 0 ? '#212529' : '#dc3545'};">
                    ₱${formatNumber(netProfit)}
                </p>
                <div class="stat-subtext">Revenue - Expenses</div>
            </div>
            
            <div class="stat-card">
                <i class="fas fa-percentage stat-icon" style="color: #17a2b8;"></i>
                <div class="stat-label">Profit Margin</div>
                <p class="stat-value">${marginPct.toFixed(1)}%</p>
                <div class="stat-subtext">Net Profit / Revenue</div>
            </div>
        `;
    }

    function formatNumber(value) {
        return Number(value).toLocaleString("en-PH", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    }
});