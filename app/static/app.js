(() => {
    "use strict";

    // --- DOM References ---
    const $ = (sel) => document.querySelector(sel);
    const dropzone = $("#dropzone");
    const fileInput = $("#file-input");
    const fileInfo = $("#file-info");
    const fileName = $("#file-name");
    const fileSize = $("#file-size");
    const progressFill = $("#progress-fill");
    const stepUpload = $("#step-upload");
    const stepPreview = $("#step-preview");
    const stepDownload = $("#step-download");
    const detDate = $("#det-date");
    const detBank = $("#det-bank");
    const detRows = $("#det-rows");
    const detType = $("#det-type");
    const metricsBody = $("#metrics-body tbody");
    const banksSection = $("#banks-section");
    const banksList = $("#banks-list");
    const manualBank = $("#manual-bank");
    const bankSelect = $("#bank-select");
    const warningsBox = $("#warnings-box");
    const btnProcess = $("#btn-process");
    const btnReset = $("#btn-reset");
    const downloadList = $("#download-list");
    const loading = $("#loading");
    const toast = $("#toast");

    let currentJobId = null;

    // --- Utilities ---
    function formatBytes(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / 1048576).toFixed(1) + " MB";
    }

    function showToast(message, duration = 4000) {
        toast.textContent = message;
        toast.classList.remove("hidden");
        requestAnimationFrame(() => toast.classList.add("toast--visible"));
        setTimeout(() => {
            toast.classList.remove("toast--visible");
            setTimeout(() => toast.classList.add("hidden"), 300);
        }, duration);
    }

    function showLoading(show) {
        if (show) {
            loading.classList.remove("hidden");
        } else {
            loading.classList.add("hidden");
        }
    }

    function showStep(step) {
        [stepUpload, stepPreview, stepDownload].forEach((s) => s.classList.add("hidden"));
        step.classList.remove("hidden");
    }

    // --- Drag & Drop ---
    dropzone.addEventListener("click", () => fileInput.click());

    dropzone.addEventListener("dragover", (e) => {
        e.preventDefault();
        dropzone.classList.add("dropzone--dragover");
    });

    dropzone.addEventListener("dragleave", () => {
        dropzone.classList.remove("dropzone--dragover");
    });

    dropzone.addEventListener("drop", (e) => {
        e.preventDefault();
        dropzone.classList.remove("dropzone--dragover");
        const files = e.dataTransfer.files;
        if (files.length > 0) handleFile(files[0]);
    });

    fileInput.addEventListener("change", () => {
        if (fileInput.files.length > 0) handleFile(fileInput.files[0]);
    });

    // --- Upload Flow ---
    async function handleFile(file) {
        const ext = file.name.split(".").pop().toLowerCase();
        if (!["csv", "xlsx", "xls"].includes(ext)) {
            showToast("Formato não suportado. Use .csv ou .xlsx");
            return;
        }

        if (file.size > 15 * 1024 * 1024) {
            showToast("Arquivo excede o limite de 15MB");
            return;
        }

        // Show file info
        fileName.textContent = file.name;
        fileSize.textContent = formatBytes(file.size);
        fileInfo.classList.remove("hidden");
        progressFill.style.width = "0%";

        // Animate progress
        let progress = 0;
        const progressInterval = setInterval(() => {
            progress = Math.min(progress + Math.random() * 15, 90);
            progressFill.style.width = progress + "%";
        }, 100);

        try {
            const formData = new FormData();
            formData.append("file", file);

            const res = await fetch("/upload", { method: "POST", body: formData });

            clearInterval(progressInterval);

            if (!res.ok) {
                const err = await res.json();
                throw new Error(err.detail || "Erro no upload");
            }

            progressFill.style.width = "100%";

            const data = await res.json();
            currentJobId = data.job_id;
            renderPreview(data);
        } catch (err) {
            clearInterval(progressInterval);
            progressFill.style.width = "0%";
            showToast(err.message || "Erro ao enviar arquivo");
        }
    }

    // --- Preview Rendering ---
    function renderPreview(data) {
        const cols = data.detected_columns;

        // Detection cards
        detDate.textContent = cols.date_column || "Não encontrada";
        detDate.style.color = cols.date_column ? "var(--accent)" : "var(--danger)";

        detBank.textContent = cols.bank_column || "Não encontrada";
        detBank.style.color = cols.bank_column ? "var(--accent)" : "var(--text-dim)";

        detRows.textContent = data.row_count.toLocaleString("pt-BR");
        detType.textContent = cols.is_multi_bank ? "Multi-Banco" : "Banco Único";
        detType.style.color = cols.is_multi_bank ? "var(--accent)" : "var(--text-secondary)";

        // Metrics table
        metricsBody.innerHTML = "";
        const metricLabels = {
            dep_pagos: "Depósitos Pagos",
            dep_expirados: "Depósitos Expirados",
            dep_devolvidos: "Depósitos Devolvidos",
            saque_pagos: "Saques Pagos",
            saque_rejeitados: "Saques Rejeitados",
            saque_devolvidos: "Saques Devolvidos",
        };

        for (const [key, label] of Object.entries(metricLabels)) {
            const originalCol = cols.metrics[key];
            const tr = document.createElement("tr");
            tr.innerHTML = `
                <td>${label}</td>
                <td>${originalCol || "—"}</td>
                <td class="${originalCol ? "status--found" : "status--missing"}">${originalCol ? "✓ detectada" : "⚠ assumindo 0"}</td>
            `;
            metricsBody.appendChild(tr);
        }

        // Banks
        if (data.detected_banks && data.detected_banks.length > 0) {
            banksList.innerHTML = "";
            data.detected_banks.forEach((bank) => {
                const tag = document.createElement("span");
                tag.className = "bank-tag";
                tag.textContent = bank;
                banksList.appendChild(tag);
            });
            banksSection.classList.remove("hidden");
            manualBank.classList.add("hidden");
        } else if (!cols.bank_column) {
            banksSection.classList.add("hidden");
            manualBank.classList.remove("hidden");
        } else {
            banksSection.classList.add("hidden");
            manualBank.classList.add("hidden");
        }

        // Warnings
        if (data.warnings && data.warnings.length > 0) {
            warningsBox.innerHTML = data.warnings.map((w) => `⚠ ${w}`).join("<br>");
            warningsBox.classList.remove("hidden");
        } else {
            warningsBox.classList.add("hidden");
        }

        showStep(stepPreview);
    }

    // --- Process ---
    btnProcess.addEventListener("click", async () => {
        if (!currentJobId) return;

        showLoading(true);

        const body = {};
        if (bankSelect && bankSelect.value.trim()) {
            body.selected_bank = bankSelect.value.trim();
        }

        try {
            const res = await fetch(`/process/${currentJobId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });

            showLoading(false);

            if (!res.ok) {
                const err = await res.json();
                throw new Error(err.detail || "Erro no processamento");
            }

            const data = await res.json();
            renderDownloads(data);
        } catch (err) {
            showLoading(false);
            showToast(err.message || "Erro ao processar dados");
        }
    });

    // --- Downloads ---
    function renderDownloads(data) {
        downloadList.innerHTML = "";

        data.files.forEach((file) => {
            const a = document.createElement("a");
            a.href = file.url;
            a.className = "download-item";
            a.download = file.name;
            a.innerHTML = `
                <div class="download-item__info">
                    <svg class="download-item__icon" viewBox="0 0 20 20" fill="currentColor">
                        <path fill-rule="evenodd" d="M3 17a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm3.293-7.707a1 1 0 011.414 0L9 10.586V3a1 1 0 112 0v7.586l1.293-1.293a1 1 0 111.414 1.414l-3 3a1 1 0 01-1.414 0l-3-3a1 1 0 010-1.414z" clip-rule="evenodd"/>
                    </svg>
                    <span class="download-item__name">${file.name}</span>
                </div>
                <span class="download-item__action">Download →</span>
            `;
            downloadList.appendChild(a);
        });

        showStep(stepDownload);
    }

    // --- Reset ---
    btnReset.addEventListener("click", () => {
        currentJobId = null;
        fileInput.value = "";
        fileInfo.classList.add("hidden");
        progressFill.style.width = "0%";
        bankSelect.value = "";
        showStep(stepUpload);
    });
})();
