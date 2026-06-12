(function () {
    const config = window.FUND_PAGE_CONFIG || {};
    const input = document.getElementById("fundCodesInput");
    const refreshButton = document.getElementById("refreshFundsButton");
    const statusEl = document.getElementById("fundStatus");
    const grid = document.getElementById("fundGrid");
    const refreshTime = document.getElementById("fundRefreshTime");

    function setStatus(message, variant) {
        statusEl.textContent = message;
        statusEl.className = `fund-status ${variant ? `fund-status-${variant}` : ""}`;
    }

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            "\"": "&quot;",
            "'": "&#39;",
        }[char]));
    }

    function formatNumber(value, digits) {
        if (value === null || value === undefined || Number.isNaN(Number(value))) {
            return "--";
        }
        return Number(value).toFixed(digits);
    }

    function formatPercent(value) {
        const formatted = formatNumber(value, 2);
        return formatted === "--" ? formatted : `${formatted}%`;
    }

    function trendClass(value) {
        if (value === null || value === undefined || Number.isNaN(Number(value))) {
            return "is-flat";
        }
        if (Number(value) > 0) {
            return "is-up";
        }
        if (Number(value) < 0) {
            return "is-down";
        }
        return "is-flat";
    }

    function drawSparkline(canvas, history) {
        const ctx = canvas.getContext("2d");
        const width = canvas.width;
        const height = canvas.height;
        const values = history
            .map((item) => Number(item.net_value))
            .filter((value) => !Number.isNaN(value));

        ctx.clearRect(0, 0, width, height);
        ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
        ctx.lineWidth = 1;
        for (let i = 1; i < 4; i += 1) {
            const y = (height / 4) * i;
            ctx.beginPath();
            ctx.moveTo(0, y);
            ctx.lineTo(width, y);
            ctx.stroke();
        }

        if (values.length < 2) {
            ctx.fillStyle = "rgba(226, 232, 240, 0.7)";
            ctx.fillText("暂无足够趋势数据", 16, height / 2);
            return;
        }

        const min = Math.min(...values);
        const max = Math.max(...values);
        const range = max - min || 1;
        ctx.strokeStyle = values[values.length - 1] >= values[0] ? "#ef4444" : "#22c55e";
        ctx.lineWidth = 3;
        ctx.beginPath();
        values.forEach((value, index) => {
            const x = (width / (values.length - 1)) * index;
            const y = height - ((value - min) / range) * (height - 24) - 12;
            if (index === 0) {
                ctx.moveTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
        });
        ctx.stroke();
    }

    function createFundCard(fund) {
        const card = document.createElement("article");
        const growthClass = trendClass(fund.estimate_growth_rate ?? fund.daily_growth_rate);
        card.className = "fund-card panel-card";
        const safeCode = escapeHtml(fund.code);
        const safeName = escapeHtml(fund.name);
        card.innerHTML = `
            <div class="fund-card-header">
                <div>
                    <div class="fund-code">${safeCode}</div>
                    <h2 class="fund-name">${safeName}</h2>
                </div>
                <div class="fund-growth ${growthClass}">${formatPercent(fund.estimate_growth_rate ?? fund.daily_growth_rate)}</div>
            </div>
            <div class="fund-metrics">
                <div><span>单位净值</span><strong>${formatNumber(fund.current_net_value, 4)}</strong></div>
                <div><span>估算净值</span><strong>${formatNumber(fund.estimated_net_value, 4)}</strong></div>
                <div><span>日涨跌额</span><strong class="${trendClass(fund.growth_amount)}">${formatNumber(fund.growth_amount, 4)}</strong></div>
            </div>
            <canvas class="fund-sparkline" width="520" height="180" aria-label="${safeName} 净值趋势图"></canvas>
            <div class="fund-card-footer">
                <span>净值日期：${fund.net_value_date || "--"}</span>
                <span>估值时间：${fund.estimate_time || "--"}</span>
            </div>
        `;
        drawSparkline(card.querySelector("canvas"), fund.history || []);
        return card;
    }

    async function refreshFunds() {
        const codes = input.value.trim();
        refreshButton.disabled = true;
        setStatus("正在获取基金最新数据...", "loading");
        try {
            const params = new URLSearchParams({ codes });
            const response = await fetch(`${config.fundApiUrl}?${params.toString()}`, {
                headers: { Accept: "application/json" },
            });
            const payload = await response.json();
            if (!response.ok || !payload.success) {
                throw new Error(payload.message || "基金数据获取失败。");
            }
            grid.replaceChildren(...payload.data.items.map(createFundCard));
            refreshTime.textContent = `已刷新：${new Date(payload.data.refreshed_at).toLocaleString()}`;
            setStatus(`已加载 ${payload.data.items.length} 只基金，数据来自东方财富公开接口。`, "success");
        } catch (error) {
            setStatus(error.message || "基金数据获取失败，请稍后重试。", "error");
        } finally {
            refreshButton.disabled = false;
        }
    }

    refreshButton.addEventListener("click", refreshFunds);
    input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
            refreshFunds();
        }
    });
    refreshFunds();
}());
