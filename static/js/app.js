/* ═══════════════════════════════════════════════════════════════════
   COG Analysis – Frontend Application
   ═══════════════════════════════════════════════════════════════════ */

(function () {
    "use strict";

    /* ── State ──────────────────────────────────────────────────── */
    let locations = [];
    let flows = [];
    let optimizationResult = null;

    const nodeSizes = {
        supplier: 12,
        customer: 8,
        warehouse: 14,
        cog: 16,
    };
    let flowScaleFactor = 5;

    /* ── Leaflet Setup ─────────────────────────────────────────── */
    const map = L.map("map", {
        center: [22, -100],
        zoom: 5,
        zoomControl: true,
        preferCanvas: true,
    });

    L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
        attribution: '&copy; <a href="https://carto.com/">CARTO</a>',
        subdomains: "abcd",
        maxZoom: 19,
    }).addTo(map);

    const layerGroups = {
        suppliers: L.layerGroup().addTo(map),
        customers: L.layerGroup().addTo(map),
        warehouses: L.layerGroup().addTo(map),
        cogs: L.layerGroup().addTo(map),
        originalFlows: L.layerGroup().addTo(map),
        optimizedFlows: L.layerGroup().addTo(map),
        labels: L.layerGroup().addTo(map),
    };

    /* ── DOM Refs ──────────────────────────────────────────────── */
    const $  = (sel) => document.querySelector(sel);
    const fileInput            = $("#fileInput");
    const uploadZone           = $("#uploadZone");
    const dataStatus           = $("#dataStatus");
    const numCogsInput         = $("#numCogs");
    const btnOptimize          = $("#btnOptimize");
    const btnExportInput       = $("#btnExportInput");
    const btnExportOutput      = $("#btnExportOutput");
    const btnLoadSample        = $("#btnLoadSample");
    const btnDownloadTemplate  = $("#btnDownloadTemplate");
    const btnDownloadTemplate2 = $("#btnDownloadTemplate2");
    const summarySection       = $("#summarySection");
    const summaryContent       = $("#summaryContent");
    const optimizerStatus      = $("#optimizerStatus");
    const loadingOverlay       = $("#loadingOverlay");
    const loadingText          = $("#loadingText");
    const sidebarToggle        = $("#sidebarToggle");
    const sidebar              = $("#sidebar");

    /* ── Helpers ────────────────────────────────────────────────── */
    function showToast(msg, type = "info") {
        const container = $("#toastContainer");
        const toast = document.createElement("div");
        toast.className = `custom-toast ${type}`;
        const icon = type === "success" ? "bi-check-circle-fill"
                   : type === "error"   ? "bi-exclamation-triangle-fill"
                   : "bi-info-circle-fill";
        toast.innerHTML = `<i class="bi ${icon}"></i> ${msg}`;
        container.appendChild(toast);
        setTimeout(() => { toast.style.opacity = "0"; setTimeout(() => toast.remove(), 300); }, 4000);
    }

    function showLoading(text) {
        loadingText.textContent = text;
        loadingOverlay.classList.add("active");
    }

    function hideLoading() {
        loadingOverlay.classList.remove("active");
    }

    function formatNumber(n) {
        if (n >= 1e6) return (n / 1e6).toFixed(1) + "M";
        if (n >= 1e3) return (n / 1e3).toFixed(1) + "K";
        return n.toLocaleString();
    }

    /* ── Node Type Helpers ─────────────────────────────────────── */
    function getNodeType(type) {
        const t = (type || "").toLowerCase();
        if (["supplier", "supply", "plant", "factory"].includes(t)) return "supplier";
        if (["customer", "demand"].includes(t)) return "customer";
        if (["warehouse", "dc", "distribution center"].includes(t)) return "warehouse";
        if (t === "cog") return "cog";
        return "customer";
    }

    function getLayerGroup(nodeType) {
        switch (nodeType) {
            case "supplier":  return layerGroups.suppliers;
            case "customer":  return layerGroups.customers;
            case "warehouse": return layerGroups.warehouses;
            case "cog":       return layerGroups.cogs;
            default:          return layerGroups.customers;
        }
    }

    /* ── SVG Marker Factories ──────────────────────────────────── */
    function createTriangleIcon(size, color = "#F59E0B", stroke = "#D97706") {
        const s = size;
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24">
            <polygon points="12,2 22,22 2,22" fill="${color}" stroke="${stroke}" stroke-width="2"
                     filter="url(#shadow)"/>
            <defs><filter id="shadow"><feDropShadow dx="0" dy="1" stdDeviation="1" flood-opacity="0.25"/></filter></defs>
        </svg>`;
        return L.divIcon({
            html: svg,
            className: "custom-marker",
            iconSize: [s, s],
            iconAnchor: [s / 2, s],
            popupAnchor: [0, -s],
        });
    }

    function createCircleIcon(size, color = "#6699ee", stroke = "#3B82F6") {
        const s = size;
        const r = s / 2 - 2;
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 ${s} ${s}">
            <circle cx="${s/2}" cy="${s/2}" r="${r}" fill="${color}" stroke="${stroke}" stroke-width="2"
                    filter="url(#shadow)"/>
            <defs><filter id="shadow"><feDropShadow dx="0" dy="1" stdDeviation="1" flood-opacity="0.2"/></filter></defs>
        </svg>`;
        return L.divIcon({
            html: svg,
            className: "custom-marker",
            iconSize: [s, s],
            iconAnchor: [s / 2, s / 2],
            popupAnchor: [0, -s / 2],
        });
    }

    function createSquareIcon(size, color = "#10B981", stroke = "#059669") {
        const s = size;
        const m = 2;
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 ${s} ${s}">
            <rect x="${m}" y="${m}" width="${s-2*m}" height="${s-2*m}" rx="2"
                  fill="${color}" stroke="${stroke}" stroke-width="2"
                  filter="url(#shadow)"/>
            <defs><filter id="shadow"><feDropShadow dx="0" dy="1" stdDeviation="1" flood-opacity="0.2"/></filter></defs>
        </svg>`;
        return L.divIcon({
            html: svg,
            className: "custom-marker",
            iconSize: [s, s],
            iconAnchor: [s / 2, s / 2],
            popupAnchor: [0, -s / 2],
        });
    }

    function createStarIcon(size, color = "#EF4444", stroke = "#DC2626") {
        const s = size;
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 24 24">
            <polygon points="12,1 14.8,8.6 23,9.4 17,14.6 18.8,23 12,18.8 5.2,23 7,14.6 1,9.4 9.2,8.6"
                     fill="${color}" stroke="${stroke}" stroke-width="1.2"
                     filter="url(#shadow)"/>
            <defs><filter id="shadow"><feDropShadow dx="0" dy="1" stdDeviation="1.5" flood-opacity="0.3"/></filter></defs>
        </svg>`;
        return L.divIcon({
            html: svg,
            className: "custom-marker",
            iconSize: [s, s],
            iconAnchor: [s / 2, s / 2],
            popupAnchor: [0, -s / 2],
        });
    }

    function getIcon(nodeType, size) {
        switch (nodeType) {
            case "supplier":  return createTriangleIcon(size);
            case "customer":  return createCircleIcon(size);
            case "warehouse": return createSquareIcon(size);
            case "cog":       return createStarIcon(size);
            default:          return createCircleIcon(size);
        }
    }

    /* ── Popup HTML ────────────────────────────────────────────── */
    function popupHTML(loc) {
        const nt = getNodeType(loc.type);
        let html = `<div class="popup-title">${loc.name}</div>`;
        html += `<span class="popup-type ${nt}">${loc.type}</span><br>`;
        html += `<b>ID:</b> ${loc.id}<br>`;
        html += `<b>Lat:</b> ${loc.latitude.toFixed(4)}, <b>Lon:</b> ${loc.longitude.toFixed(4)}`;
        if (loc.total_volume !== undefined) {
            html += `<br><b>Total Volume:</b> ${formatNumber(loc.total_volume)}`;
        }
        if (loc.assigned_locations) {
            html += `<br><b>Assigned:</b> ${loc.assigned_locations.length} locations`;
        }
        return html;
    }

    /* ── Render Map ────────────────────────────────────────────── */
    function renderMap() {
        Object.values(layerGroups).forEach((lg) => lg.clearLayers());

        if (locations.length === 0) return;

        const locMap = {};
        locations.forEach((l) => { locMap[l.id] = l; });

        const allLocs = [...locations];
        if (optimizationResult) {
            optimizationResult.cog_sites.forEach((c) => {
                locMap[c.id] = c;
                allLocs.push(c);
            });
        }

        // Draw flow lines FIRST (so nodes appear on top)
        const allFlows = [];
        if (flows.length > 0) {
            flows.forEach((f) => allFlows.push({ ...f, _type: "original" }));
        }
        if (optimizationResult) {
            optimizationResult.optimized_flows.forEach((f) =>
                allFlows.push({ ...f, _type: "optimized" })
            );
        }

        const volumes = allFlows.map((f) => f.volume);
        const minVol = Math.min(...volumes, 1);
        const maxVol = Math.max(...volumes, 1);
        const volRange = maxVol - minVol || 1;

        const minThick = 1;
        const maxThick = flowScaleFactor * 2;

        allFlows.forEach((f) => {
            const origin = locMap[f.origin_id];
            const dest = locMap[f.destination_id];
            if (!origin || !dest) return;

            const thickness = minThick + ((f.volume - minVol) / volRange) * (maxThick - minThick);
            const isOpt = f._type === "optimized";

            const polyline = L.polyline(
                [[origin.latitude, origin.longitude], [dest.latitude, dest.longitude]],
                {
                    color: isOpt ? "#27AE60" : "#E74C3C",
                    weight: thickness,
                    opacity: isOpt ? 0.7 : 0.45,
                    dashArray: isOpt ? "8, 5" : null,
                    lineCap: "round",
                }
            );

            polyline.bindPopup(
                `<b>${f.origin_id}</b> → <b>${f.destination_id}</b><br>` +
                `Volume: ${formatNumber(f.volume)}<br>` +
                `${f.product ? "Product: " + f.product + "<br>" : ""}` +
                `Type: ${isOpt ? "Optimized" : "Original"}`
            );

            const lg = isOpt ? layerGroups.optimizedFlows : layerGroups.originalFlows;
            polyline.addTo(lg);
        });

        // Draw nodes
        allLocs.forEach((loc) => {
            const nt = getNodeType(loc.type);
            const size = nodeSizes[nt] || 10;
            const icon = getIcon(nt, size);

            const marker = L.marker([loc.latitude, loc.longitude], { icon, zIndexOffset: nt === "cog" ? 1000 : 100 });
            marker.bindPopup(popupHTML(loc));
            marker.addTo(getLayerGroup(nt));

            if ($("#toggleLabels").checked) {
                const tooltip = L.tooltip({
                    permanent: true,
                    direction: "right",
                    offset: [size / 2 + 2, 0],
                    className: "node-label",
                });
                tooltip.setContent(loc.name);
                const labelMarker = L.marker([loc.latitude, loc.longitude], {
                    icon: L.divIcon({ html: "", className: "", iconSize: [0, 0] }),
                });
                labelMarker.bindTooltip(tooltip);
                labelMarker.addTo(layerGroups.labels);
            }
        });

        // Fit bounds
        const bounds = L.latLngBounds(
            allLocs.map((l) => [l.latitude, l.longitude])
        );
        map.fitBounds(bounds.pad(0.1));
    }

    /* ── Data Loading ──────────────────────────────────────────── */
    function handleDataLoaded(data) {
        locations = data.locations || [];
        flows = data.flows || [];
        optimizationResult = null;

        dataStatus.textContent = data.message || `${locations.length} locations, ${flows.length} flows`;
        dataStatus.classList.add("loaded");
        btnOptimize.disabled = false;
        btnExportInput.disabled = false;
        btnExportOutput.disabled = true;
        summarySection.style.display = "none";

        renderMap();
        showToast(data.message || "Data loaded successfully", "success");
    }

    /* ── File Upload ───────────────────────────────────────────── */
    uploadZone.addEventListener("click", () => fileInput.click());

    uploadZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        uploadZone.classList.add("drag-over");
    });

    uploadZone.addEventListener("dragleave", () => {
        uploadZone.classList.remove("drag-over");
    });

    uploadZone.addEventListener("drop", (e) => {
        e.preventDefault();
        uploadZone.classList.remove("drag-over");
        if (e.dataTransfer.files.length) {
            uploadFile(e.dataTransfer.files[0]);
        }
    });

    fileInput.addEventListener("change", () => {
        if (fileInput.files.length) {
            uploadFile(fileInput.files[0]);
        }
    });

    async function uploadFile(file) {
        showLoading("Uploading and parsing data...");
        const fd = new FormData();
        fd.append("file", file);

        try {
            const res = await fetch("/api/upload", { method: "POST", body: fd });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Upload failed");
            handleDataLoaded(data);
        } catch (err) {
            showToast(err.message, "error");
        } finally {
            hideLoading();
            fileInput.value = "";
        }
    }

    /* ── Load Sample Data ──────────────────────────────────────── */
    btnLoadSample.addEventListener("click", async () => {
        showLoading("Loading sample data...");
        try {
            const res = await fetch("/api/sample");
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Failed to load sample data");
            handleDataLoaded(data);
        } catch (err) {
            showToast(err.message, "error");
        } finally {
            hideLoading();
        }
    });

    /* ── Download Template ─────────────────────────────────────── */
    btnDownloadTemplate.addEventListener("click", () => {
        window.location.href = "/api/template";
        showToast("Template download started", "info");
    });

    /* ── COG Counter ───────────────────────────────────────────── */
    $("#cogMinus").addEventListener("click", () => {
        const v = parseInt(numCogsInput.value, 10);
        if (v > 1) numCogsInput.value = v - 1;
    });

    $("#cogPlus").addEventListener("click", () => {
        const v = parseInt(numCogsInput.value, 10);
        if (v < 20) numCogsInput.value = v + 1;
    });

    /* ── Run Optimization ──────────────────────────────────────── */
    btnOptimize.addEventListener("click", async () => {
        const numCogs = parseInt(numCogsInput.value, 10);
        if (numCogs < 1 || numCogs > 20) {
            showToast("Number of COG sites must be between 1 and 20", "error");
            return;
        }

        showLoading("Running COG optimization...");
        optimizerStatus.innerHTML = '<span style="color:#94A3B8;">Computing...</span>';

        try {
            const res = await fetch("/api/optimize", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ num_cogs: numCogs }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Optimization failed");

            optimizationResult = data;
            renderMap();
            showSummary(data.summary);
            btnExportOutput.disabled = false;
            optimizerStatus.innerHTML = '<span style="color:#059669;">✓ Optimization complete</span>';
            showToast(`Found ${data.cog_sites.length} optimal COG site(s)`, "success");
        } catch (err) {
            optimizerStatus.innerHTML = `<span style="color:#EF4444;">✗ ${err.message}</span>`;
            showToast(err.message, "error");
        } finally {
            hideLoading();
        }
    });

    /* ── Summary Display ───────────────────────────────────────── */
    function showSummary(summary) {
        summarySection.style.display = "block";
        const laneRed = summary.lane_reduction_pct;
        const laneIsPositive = laneRed >= 0;

        summaryContent.innerHTML = `
            <div class="summary-card">
                <span class="label">COG Sites</span>
                <span class="value">${summary.num_cog_sites}</span>
            </div>
            <div class="summary-card">
                <span class="label">Demand Points</span>
                <span class="value">${summary.num_demand_points}</span>
            </div>
            <div class="summary-card">
                <span class="label">Supply Points</span>
                <span class="value">${summary.num_supply_points}</span>
            </div>
            <div class="summary-card">
                <span class="label">Total Network Volume</span>
                <span class="value">${formatNumber(summary.total_volume)}</span>
            </div>
            <div class="summary-card">
                <span class="label">Avg. Demand-to-COG Distance</span>
                <span class="value">${formatNumber(summary.avg_demand_to_cog_km)} km</span>
            </div>
            <div class="summary-card">
                <span class="label">Original Wt. Distance</span>
                <span class="value">${formatNumber(summary.original_weighted_distance)}</span>
            </div>
            <div class="summary-card">
                <span class="label">Optimized Wt. Distance</span>
                <span class="value">${formatNumber(summary.optimized_weighted_distance)}</span>
            </div>
            <div class="summary-card">
                <span class="label">Original / Optimized Lanes</span>
                <span class="value">${summary.original_lanes} → ${summary.optimized_lanes}</span>
            </div>
            <div class="summary-card ${laneIsPositive ? 'improvement' : 'negative'}">
                <span class="label">Lane Consolidation</span>
                <span class="value">${laneIsPositive ? '↓' : '↑'} ${Math.abs(laneRed).toFixed(1)}%</span>
            </div>
        `;
    }

    /* ── Downloads ──────────────────────────────────────────────── */
    btnExportInput.addEventListener("click", () => {
        window.location.href = "/api/export-input";
        showToast("Input data download started", "info");
    });

    btnExportOutput.addEventListener("click", () => {
        window.location.href = "/api/export";
        showToast("Output results download started", "info");
    });

    btnDownloadTemplate2.addEventListener("click", () => {
        window.location.href = "/api/template";
        showToast("Template download started", "info");
    });

    /* ── Node Size Sliders ─────────────────────────────────────── */
    function setupSlider(id, nodeType, valId) {
        const slider = $(id);
        const valSpan = $(valId);
        slider.addEventListener("input", () => {
            nodeSizes[nodeType] = parseInt(slider.value, 10);
            valSpan.textContent = slider.value;
            renderMap();
        });
    }

    setupSlider("#sizeSupplier",  "supplier",  "#valSupplier");
    setupSlider("#sizeCustomer",  "customer",  "#valCustomer");
    setupSlider("#sizeWarehouse", "warehouse", "#valWarehouse");
    setupSlider("#sizeCog",       "cog",       "#valCog");

    // Flow scale slider
    const flowSlider = $("#flowScale");
    const flowValSpan = $("#valFlowScale");
    flowSlider.addEventListener("input", () => {
        flowScaleFactor = parseInt(flowSlider.value, 10);
        flowValSpan.textContent = flowSlider.value;
        renderMap();
    });

    /* ── Layer Toggles ─────────────────────────────────────────── */
    $("#toggleOriginalFlows").addEventListener("change", function () {
        if (this.checked) map.addLayer(layerGroups.originalFlows);
        else map.removeLayer(layerGroups.originalFlows);
    });

    $("#toggleOptimizedFlows").addEventListener("change", function () {
        if (this.checked) map.addLayer(layerGroups.optimizedFlows);
        else map.removeLayer(layerGroups.optimizedFlows);
    });

    $("#toggleLabels").addEventListener("change", function () {
        if (this.checked) {
            map.addLayer(layerGroups.labels);
        } else {
            map.removeLayer(layerGroups.labels);
        }
        renderMap();
    });

    /* ── Sidebar Toggle ────────────────────────────────────────── */
    sidebarToggle.addEventListener("click", () => {
        sidebar.classList.toggle("collapsed");
        setTimeout(() => map.invalidateSize(), 350);
    });

    /* ── Initialize – auto-load sample data ──────────────────── */
    map.invalidateSize();

    (async function autoLoadSample() {
        showLoading("Loading sample data...");
        try {
            const res = await fetch("/api/sample");
            const data = await res.json();
            if (res.ok) handleDataLoaded(data);
        } catch (_) {
            /* silent – user can load manually */
        } finally {
            hideLoading();
        }
    })();
})();
