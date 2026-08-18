document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("search-input") || document.getElementById("searchInput");
    const tableBody = document.querySelector("table tbody");
    const loadMoreBtn = document.getElementById("load-more");
    const loadMoreContainer = document.getElementById("load-more-container");
    const transparencyToggle = document.getElementById("transparency-toggle");
    const didYouMeanContainer = document.getElementById("did-you-mean-container");
    const didYouMeanBtn = document.getElementById("did-you-mean-btn");
    let latestRequestId = 0;
    let currentLimit = 10;
    let currentQuery = "";
    let suggestedQuery = "";
    let transparencyMode = false;
    let selected_feedbacks = []; // Menyimpan array objek {rank: int, score: int}
    let currentSessionId = "";
    let isTop10Locked = false;
    let isTop20Submitted = false;
    let isSubmittingFeedback = false;

    // -- Fitur Evaluasi (Restore State Event HTMX) -- //
    document.body.addEventListener('htmx:afterSettlement', function (evt) {
        if (selected_feedbacks.length > 0) {
            const tableElement = document.querySelector(".recommendation-table");
            if (tableElement) {
                selected_feedbacks.forEach(item => {
                    const ratingContainer = tableElement.querySelector(`.rating-container[data-rank="${item.rank}"]`);
                    if (ratingContainer) {
                        const stars = ratingContainer.querySelectorAll('.star-btn');
                        stars.forEach(s => {
                            const sScore = parseInt(s.getAttribute('data-score'));
                            if (sScore <= item.score) {
                                s.querySelector('.material-symbols-outlined').style.fontVariationSettings = "'FILL' 1";
                                s.classList.add('bg-orange-500/20', 'text-orange-500');
                                s.classList.remove('text-orange-500/50');
                            } else {
                                s.querySelector('.material-symbols-outlined').style.fontVariationSettings = "'FILL' 0";
                                s.classList.remove('bg-orange-500/20', 'text-orange-500');
                                s.classList.add('text-orange-500/50');
                            }
                        });
                    }
                });
            }
        }
    });

    // -- Feedback Mechanism (Graded Relevance Scaling) -- //
    const tableElement = document.querySelector(".recommendation-table");
    if (tableElement) {
        tableElement.addEventListener('click', function (e) {
            const starBtn = e.target.closest('.star-btn');
            if (starBtn) {
                const container = starBtn.closest('.rating-container');
                if (!container) return;
                
                const rank = parseInt(container.getAttribute('data-rank'));
                const score = parseInt(starBtn.getAttribute('data-score'));

                const existingIndex = selected_feedbacks.findIndex(item => item.rank === rank);
                
                // Logika Toggle: Jika menekan skor yang sama, reset ke 0. Jika berbeda, update skor.
                if (existingIndex > -1) {
                    if (selected_feedbacks[existingIndex].score === score) {
                        selected_feedbacks[existingIndex].score = 0;
                    } else {
                        selected_feedbacks[existingIndex].score = score;
                    }
                } else {
                    selected_feedbacks.push({ rank: rank, score: score });
                }

                // Update Visualisasi Bintang secara Reaktif
                const currentScore = selected_feedbacks.find(f => f.rank === rank)?.score || 0;
                const stars = container.querySelectorAll('.star-btn');
                stars.forEach(s => {
                    const sScore = parseInt(s.getAttribute('data-score'));
                    const icon = s.querySelector('.material-symbols-outlined');
                    if (sScore <= currentScore) {
                        icon.style.fontVariationSettings = "'FILL' 1";
                        s.classList.add('bg-orange-500/20', 'text-orange-500');
                        s.classList.remove('text-orange-500/50');
                    } else {
                        icon.style.fontVariationSettings = "'FILL' 0";
                        s.classList.remove('bg-orange-500/20', 'text-orange-500');
                        s.classList.add('text-orange-500/50');
                    }
                });
            }
        });
    }

    // -- Fungsi Pembaruan Kontainer Dinamis (Tombol Feedback + Navigasi) -- //
    function updateDynamicContainer(isSearchActive, itemCount) {
        const dynamicContainer = document.getElementById("dynamic-feedback-container");
        if (!dynamicContainer) return;
        if (!isSearchActive) { dynamicContainer.innerHTML = ''; return; }

        const hasMoreItems = itemCount >= currentLimit;
        const loadMoreBtnHtml = hasMoreItems ? `
            <button id="dynamic-load-more-btn" class="bg-slate-700 hover:bg-slate-600 text-white font-bold py-3 px-8 rounded-xl shadow-lg transition-colors flex items-center gap-2 border border-slate-600">
                <span class="material-symbols-outlined pointer-events-none">expand_more</span> Tampilkan Rekomendasi Lainnya
            </button>` : '';

        let feedbackBtnHtml = '';
        let alertHtml = '';

        if (currentLimit <= 10) {
            if (isTop10Locked) {
                feedbackBtnHtml = `<button disabled class="bg-green-600/80 text-white font-bold py-3 px-8 rounded-xl shadow-lg flex items-center gap-2 cursor-default pointer-events-none"><span class="material-symbols-outlined">check_circle</span> Feedback Top-10 Terkirim</button>`;
                alertHtml = `<div class="mt-3 bg-green-500/10 border border-green-500/30 text-green-500 px-6 py-3 rounded-xl flex items-center gap-3 shadow-lg backdrop-blur-sm"><span class="material-symbols-outlined">check_circle</span><p class="font-medium text-sm">Feedback Top-10 berhasil dikirim. Terima kasih!</p></div>`;
            } else {
                feedbackBtnHtml = `<button id="submit-feedback-btn" class="bg-transparent border border-orange-500/70 text-orange-400 hover:bg-orange-500 hover:text-white font-bold py-3 px-8 rounded-xl shadow-lg transition-colors flex items-center gap-2"><span class="material-symbols-outlined pointer-events-none">send</span> Kirim Feedback Top-10</button>`;
            }
        } else if (currentLimit <= 20) {
            if (isTop20Submitted) {
                feedbackBtnHtml = `<button disabled class="bg-green-600/80 text-white font-bold py-3 px-8 rounded-xl shadow-lg flex items-center gap-2 cursor-default pointer-events-none"><span class="material-symbols-outlined">check_circle</span> Feedback Final Terkirim</button>`;
                alertHtml = `<div class="mt-3 bg-green-500/10 border border-green-500/30 text-green-500 px-6 py-3 rounded-xl flex items-center gap-3 shadow-lg backdrop-blur-sm"><span class="material-symbols-outlined">check_circle</span><p class="font-medium text-sm">Feedback Final Top-20 berhasil dikirim. Terima kasih atas partisipasi Anda!</p></div>`;
            } else {
                feedbackBtnHtml = `<button id="submit-feedback-btn" class="bg-transparent border border-orange-500/70 text-orange-400 hover:bg-orange-500 hover:text-white font-bold py-3 px-8 rounded-xl shadow-lg transition-colors flex items-center gap-2"><span class="material-symbols-outlined pointer-events-none">send</span> Kirim Feedback Final Top-20</button>`;
            }
        }

        dynamicContainer.innerHTML = `
            <div class="mt-8 flex flex-col items-center justify-center gap-4">
                <div class="flex items-center gap-4 flex-wrap justify-center">${feedbackBtnHtml}${loadMoreBtnHtml}</div>
                ${alertHtml}
            </div>`;
    }

    function delay(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    // Fungsi asinkronus (async/await) untuk membungkus pengiriman payload JSON feedback (session_id, query, exposure, feedbacks).
    // Mengimplementasikan metode deduplikasi dan penggabungan state kumulatif (Merge & Deduplicate) untuk mendukung perhitungan NDCG.
    async function submitFeedback(exposureOverride = null, options = {}) {
        if (isSubmittingFeedback) return false;

        const effectiveExposure = exposureOverride === 10 || exposureOverride === 20
            ? exposureOverride
            : (currentLimit <= 10 ? 10 : 20);

        const submitBtn = document.querySelector('#submit-feedback-btn');
        const originalLabel = submitBtn ? submitBtn.innerHTML : '';

        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="material-symbols-outlined pointer-events-none" style="animation: spin 1s linear infinite;">sync</span> Mengirim...';
            submitBtn.classList.add('opacity-50', 'cursor-not-allowed');
        }

        let cumulativeFeedbacks = [];
        if (effectiveExposure > 10 && window.top10SelectedItems && window.top10SelectedItems.length > 0) {
            const uniqueMap = new Map();
            // Masukkan data Top-10 lama
            window.top10SelectedItems.forEach(item => {
                uniqueMap.set(item.rank, item);
            });
            // Gabungkan/Update dengan data Top-20 baru
            selected_feedbacks.forEach(item => {
                uniqueMap.set(item.rank, item);
            });
            cumulativeFeedbacks = Array.from(uniqueMap.values());
        } else {
            cumulativeFeedbacks = [...selected_feedbacks];
        }

        // Format data feedback untuk backend: Hanya mengirim item dengan score > 0
        const payloadFeedbacks = cumulativeFeedbacks
            .filter(item => item.score > 0)
            .map(item => ({
                rank: item.rank,
                score: item.score
            }));

        isSubmittingFeedback = true;

        try {
            const response = await fetch('/submit-feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    session_id: currentSessionId,
                    query: currentQuery,
                    exposure: effectiveExposure,
                    feedbacks: payloadFeedbacks
                })
            });
            const data = await response.json().catch(() => ({}));

            if (!response.ok || !data.success) {
                throw new Error(data.message || `HTTP ${response.status}`);
            }

            if (effectiveExposure <= 10) {
                isTop10Locked = true;
                window.top10SelectedItems = JSON.parse(JSON.stringify(selected_feedbacks));
                selected_feedbacks = [];
            } else {
                isTop20Submitted = true;
            }

            if (window.lastItems) {
                renderTableRows(window.lastItems, true);
                document.body.dispatchEvent(new Event('htmx:afterSettlement'));
            }
            const items = window.lastItems || [];
            updateDynamicContainer(true, items.length);
            return true;
        } catch (err) {
            console.error("Error submitting feedback:", err);
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalLabel || '<span class="material-symbols-outlined pointer-events-none">send</span> Ulangi Kirim';
                submitBtn.classList.remove('opacity-50', 'cursor-not-allowed');
            }
            if (!options.silent) {
                alert('Gagal mengirim feedback. Silakan coba lagi.');
            }
            return false;
        } finally {
            isSubmittingFeedback = false;
        }
    }

    // Submit Feedback Action
    document.addEventListener('click', async function (e) {
        const submitBtn = e.target.closest('#submit-feedback-btn');
        if (!submitBtn) return;
        e.preventDefault();
        await submitFeedback();
    });

    // ── LOGIKA MEKANISME KUNCI OTOMATIS (AUTO-LOCK BACKGROUND) ──
    // Mekanisme auto-submit latar belakang untuk Top-20 kini dipicu JIKA ada minimal 1 item rekomendasi yang diubah skornya (score > 0).
    async function handleLoadMoreRequest() {
        const isTransitionFromTop20 = currentLimit === 20;
        if (isTransitionFromTop20 && !isTop20Submitted) {
            const hasActiveFeedback = selected_feedbacks.some(f => f.score > 0);
            if (hasActiveFeedback) {
                const autoSaved = await submitFeedback(20, { silent: true });
                if (!autoSaved) return;
                await delay(700);
            }
        }

        currentLimit += 10;
        fetchRecommendations(currentQuery, currentLimit);
    }

    // Delegated Click: Tombol Navigasi Dinamis
    document.addEventListener('click', async function (e) {
        const loadBtn = e.target.closest('#dynamic-load-more-btn');
        if (!loadBtn) return;

        loadBtn.disabled = true;
        try {
            await handleLoadMoreRequest();
        } finally {
            loadBtn.disabled = false;
        }
    });

    // ── Transparency Mode Toggle ─────────────────────────────────────
    function setTransparencyMode(active) {
        transparencyMode = active;
        document.querySelectorAll(".score-col").forEach((el) => {
            if (active) {
                el.classList.add("active");
            } else {
                el.classList.remove("active");
            }
        });
    }

    if (transparencyToggle) {
        transparencyToggle.addEventListener("change", (e) => {
            setTransparencyMode(e.target.checked);
        });
    }

    if (searchInput) {
        searchInput.addEventListener("keydown", (event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            startNewSearch(searchInput.value);
        });
    }

    if (didYouMeanBtn) {
        didYouMeanBtn.addEventListener("click", () => {
            if (!suggestedQuery) return;
            if (searchInput) {
                searchInput.value = suggestedQuery;
                searchInput.focus();
            }
            startNewSearch(suggestedQuery);
        });
    }

    if (loadMoreBtn) {
        loadMoreBtn.addEventListener("click", async () => {
            loadMoreBtn.disabled = true;
            try {
                await handleLoadMoreRequest();
            } finally {
                loadMoreBtn.disabled = false;
            }
        });
    }

    function fetchRecommendations(query = "", limit = 10) {
        const requestId = ++latestRequestId;
        const url = `/api/recommend?q=${encodeURIComponent(query)}&limit=${limit}`;

        const shouldRestoreFocus = !!searchInput && document.activeElement === searchInput;
        const caretStart = shouldRestoreFocus ? searchInput.selectionStart : null;
        const caretEnd = shouldRestoreFocus ? searchInput.selectionEnd : null;

        fetch(url)
            .then((response) => {
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                return response.json();
            })
            .then((payload) => {
                if (requestId !== latestRequestId) return;

                const tableTitle = document.getElementById("table-title");
                const fallbackAlert = document.getElementById("fallback-alert");

                if (payload && payload.success) {
                    const isSearchActive = query && query.trim() !== "" && !payload.is_fallback;
                    const activeQuery = (payload.active_query || payload.corrected_query || payload.original_query || query || "").trim();

                    if (limit <= 10) { selected_feedbacks = []; }

                    const theadRow = document.querySelector("table thead tr");
                    let feedbackTh = theadRow.querySelector(".feedback-header");

                    if (isSearchActive) {
                        if (!feedbackTh) {
                            feedbackTh = document.createElement("th");
                            feedbackTh.className = "px-6 py-5 text-sm font-bold uppercase tracking-wider text-slate-400 feedback-header text-center";
                            feedbackTh.textContent = "Feedback";
                            const scoreCols = theadRow.querySelectorAll(".score-col");
                            if (scoreCols.length > 0) {
                                theadRow.insertBefore(feedbackTh, scoreCols[0]);
                            } else {
                                theadRow.appendChild(feedbackTh);
                            }
                        }
                    } else {
                        if (feedbackTh) {
                            feedbackTh.remove();
                        }
                    }

                    if (fallbackAlert) {
                        if (payload.is_fallback) {
                            fallbackAlert.classList.remove("hidden");
                        } else {
                            fallbackAlert.classList.add("hidden");
                        }
                    }

                    if (tableTitle) {
                        if (!query || query.trim() === "" || payload.is_fallback) {
                            tableTitle.textContent = "Rekomendasi Kuliner Populer di Kabupaten Klaten";
                        } else {
                            tableTitle.innerHTML = `Rekomendasi Kuliner Berdasarkan Pencarian Anda <span class="text-primary">"${escapeHtml(activeQuery)}"</span>`;
                        }
                    }

                    updateDidYouMean(payload, query, isSearchActive);

                    const items = payload.data || [];
                    window.lastItems = items;
                    renderTableRows(items, isSearchActive);
                    document.body.dispatchEvent(new Event('htmx:afterSettlement'));
                    updateDynamicContainer(isSearchActive, items.length);
                    if (loadMoreContainer) { loadMoreContainer.classList.add("hidden"); }
                } else {
                    if (fallbackAlert) fallbackAlert.classList.add("hidden");
                    updateDidYouMean({}, query, false);
                    renderTableRows([]);
                    if (loadMoreContainer) loadMoreContainer.classList.add("hidden");
                }
            })
            .catch((error) => {
                console.error("Error fetching recommendations:", error);
                if (requestId === latestRequestId) {
                    updateDidYouMean({}, query, false);
                    renderTableRows([]);
                }
            })
            .finally(() => {
                if (shouldRestoreFocus && searchInput) {
                    window.requestAnimationFrame(() => {
                        searchInput.focus();
                        if (typeof caretStart === "number" && typeof caretEnd === "number") {
                            searchInput.setSelectionRange(caretStart, caretEnd);
                        }
                    });
                }
            });
    }

    function sanitizeMapUrl(value) {
        if (!value) return "";
        try {
            const parsed = new URL(String(value), window.location.origin);
            if (parsed.protocol === "http:" || parsed.protocol === "https:") {
                return parsed.href;
            }
            return "";
        } catch {
            return "";
        }
    }

    function escapeHtml(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function renderTableRows(items, isSearchActive = false) {
        if (!tableBody) return;

        tableBody.classList.remove("table-fade-in");
        void tableBody.offsetWidth;

        tableBody.innerHTML = "";
        if (!Array.isArray(items) || items.length === 0) {
            tableBody.innerHTML = `<tr><td colspan="${isSearchActive ? 11 : 10}" class="px-6 py-6 text-center text-slate-400">Tidak ada hasil ditemukan.</td></tr>`;
            tableBody.classList.add("table-fade-in");
            return;
        }

        items.forEach((item, index) => {
            const tr = document.createElement("tr");
            tr.className = "hover:bg-white/5 transition-colors border-b border-slate-700/50";

            const displayCategory = item.category || "Kuliner";
            const mapPinIcon = `
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.8" stroke="currentColor" class="w-4 h-4">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M12 21s-7-4.5-7-11a7 7 0 1114 0c0 6.5-7 11-7 11z"></path>
                    <circle cx="12" cy="10" r="2.5"></circle>
                </svg>
            `;
            const mapUrl = sanitizeMapUrl(item.url);
            const safeAddress = escapeHtml(item.address || "Hubungi Toko");
            const safeName = escapeHtml(item.name || "Kuliner");
            const addressCell = mapUrl
                ? `
                    <div class="flex items-start gap-2">
                        <a href="${mapUrl}" target="_blank" rel="noopener noreferrer" class="text-orange-500 hover:text-orange-400 hover:scale-110 transition-transform transition-colors duration-150 mt-0.5" aria-label="Buka lokasi ${safeName} di Google Maps">
                            ${mapPinIcon}
                        </a>
                        <span class="italic">${safeAddress}</span>
                    </div>
                `
                : `
                    <div class="flex items-start gap-2">
                        <span class="text-slate-500 mt-0.5" aria-hidden="true">${mapPinIcon}</span>
                        <span class="italic">${safeAddress}</span>
                    </div>
                `;

            const rank = index + 1;
            const isLockedBtn = (isTop10Locked && rank <= 10) || (isTop20Submitted && rank <= 20);
            const isOutOfScope = rank > 20;

            let feedbackCell = '';
            if (isSearchActive) {
                if (isOutOfScope) {
                    feedbackCell = `<td class="px-6 py-6"></td>`;
                } else if (isLockedBtn) {
                    // Logic untuk baris yang dikunci (locked) - Menampilkan status tersimpan dengan bintang sesuai pilihan terakhir
                    const savedScore = (window.top10SelectedItems || []).find(f => f.rank === rank)?.score || 
                                       (isTop20Submitted ? (selected_feedbacks.find(f => f.rank === rank)?.score || 0) : 0);
                    
                    let starsHtml = '';
                    for (let s = 1; s <= 3; s++) {
                        const isFilled = s <= savedScore;
                        starsHtml += `<span class="material-symbols-outlined text-lg ${isFilled ? 'text-green-500' : 'text-slate-600'}" style="font-variation-settings: 'FILL' ${isFilled ? 1 : 0}">star</span>`;
                    }

                    feedbackCell = `
                        <td class="px-6 py-6 text-center">
                            <div class="flex flex-col items-center gap-1 opacity-70">
                                <div class="flex items-center justify-center gap-0.5">${starsHtml}</div>
                                <span class="text-[10px] font-bold text-green-500 uppercase tracking-wider">Tersimpan</span>
                            </div>
                        </td>`;
                } else {
                    // Logic untuk input penilaian bintang (Graded Relevance)
                    const currentScore = selected_feedbacks.find(f => f.rank === rank)?.score || 0;
                    let starsHtml = '';
                    for (let s = 1; s <= 3; s++) {
                        const isFilled = s <= currentScore;
                        starsHtml += `
                            <button type="button" 
                                class="star-btn transition-all duration-200 flex items-center justify-center p-1 rounded-md border border-orange-500/30 text-orange-500/40 hover:border-orange-500 hover:text-orange-500 bg-transparent" 
                                data-score="${s}">
                                <span class="material-symbols-outlined text-lg pointer-events-none" style="font-variation-settings: 'FILL' ${isFilled ? 1 : 0}">star</span>
                            </button>`;
                    }

                    feedbackCell = `
                        <td class="px-6 py-6 text-center">
                            <div class="flex items-center justify-center gap-1 rating-container" data-rank="${rank}">
                                ${starsHtml}
                            </div>
                        </td>`;
                }
            }

            tr.innerHTML = `
                <td class="px-6 py-6 text-center text-sm font-bold text-slate-300 w-16">${rank}</td>
                <td class="px-6 py-6 font-semibold dark:text-white">${item.name || "-"}</td>
                <td class="px-6 py-6">
                    <span class="bg-primary/20 text-primary px-3 py-1 rounded-md text-sm font-medium border border-primary/30">
                        ${displayCategory}
                    </span>
                </td>
                <td class="px-6 py-6">
                    <div class="flex items-center gap-1 text-primary">
                        <span class="material-symbols-outlined text-sm" style="font-variation-settings: 'FILL' 1">star</span>
                        <span class="ml-1 text-slate-300">${item.rating ?? 0}</span>
                    </div>
                </td>
                <td class="px-6 py-6 text-slate-400 text-sm">${item.reviews ?? 0}</td>
                <td class="px-6 py-6 font-medium text-primary">${item.price_range || "---"}</td>
                <td class="px-6 py-6 text-slate-400 text-sm">${addressCell}</td>
                ${feedbackCell}
                <td class="px-6 py-6 score-col${transparencyMode ? ' active' : ''}"><span class="score-value score-pbf">${(item.pbf_score ?? 0).toFixed(3)}</span></td>
                <td class="px-6 py-6 score-col${transparencyMode ? ' active' : ''}"><span class="score-value score-cosine">${(item.cosine_sim ?? 0).toFixed(3)}</span></td>
                <td class="px-6 py-6 score-col${transparencyMode ? ' active' : ''}"><span class="score-value score-final">${(item.final_score ?? 0).toFixed(3)}</span></td>
            `;
            tableBody.appendChild(tr);
        });
        tableBody.classList.add("table-fade-in");
    }

    function startNewSearch(rawQuery) {
        currentLimit = 10;
        currentQuery = (rawQuery || "").trim();
        currentSessionId = Math.random().toString(36).substring(2, 15) + Math.random().toString(36).substring(2, 15);
        isTop10Locked = false;
        isTop20Submitted = false;
        window.top10SelectedItems = [];
        selected_feedbacks = [];
        fetchRecommendations(currentQuery, currentLimit);
    }

    function updateDidYouMean(payload, query, isSearchActive) {
        if (!didYouMeanContainer || !didYouMeanBtn) return;

        const originalQuery = String(payload.original_query || query || "").trim();
        const correctedQuery = String(payload.corrected_query || "").trim();
        const isCorrected =
            !!(payload.is_query_corrected || (originalQuery && correctedQuery && originalQuery.toLowerCase() !== correctedQuery.toLowerCase()));

        if (isSearchActive && isCorrected) {
            suggestedQuery = correctedQuery;
            didYouMeanBtn.textContent = correctedQuery;
            didYouMeanContainer.classList.remove("hidden");
        } else {
            suggestedQuery = "";
            didYouMeanBtn.textContent = "";
            didYouMeanContainer.classList.add("hidden");
        }
    }

    const loginForm = document.getElementById("loginForm");
    if (loginForm) {
        loginForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const username = document.getElementById("username").value;
            const password = document.getElementById("password").value;
            const errorDiv = document.getElementById("loginError");

            errorDiv.classList.add("hidden");

            fetch("/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ username, password })
            })
                .then(res => res.json())
                .then(data => {
                    if (data.success) {
                        window.location.href = "/admin";
                    } else {
                        errorDiv.textContent = data.message || "Invalid credentials.";
                        errorDiv.classList.remove("hidden");
                    }
                })
                .catch(err => {
                    errorDiv.textContent = "Network error occurred.";
                    errorDiv.classList.remove("hidden");
                    console.error("Login Error:", err);
                });
        });
    }

    // ── Dataset Upload via hidden file input (with validation UI) ──
    const datasetInput = document.getElementById("dataset-input");
    if (datasetInput) {
        datasetInput.addEventListener("change", () => {
            const file = datasetInput.files[0];
            if (!file) return;

            // Show verification overlay
            showValidationOverlay();

            const formData = new FormData();
            formData.append("file", file);

            fetch("/admin/upload", {
                method: "POST",
                body: formData,
            })
                .then((res) => res.json())
                .then((data) => {
                    // Hide overlay
                    hideValidationOverlay();

                    if (data.success) {
                        showUploadResultModal("success", data.message);
                    } else if (data.error_type === "structure") {
                        showUploadResultModal("structure", data.message, data.expected, data.received);
                    } else if (data.error_type === "integrity") {
                        showUploadResultModal("integrity", data.message, null, null, data.corrupt_rows);
                    } else {
                        showUploadResultModal("generic", data.message || "Upload gagal.");
                    }
                })
                .catch((err) => {
                    hideValidationOverlay();
                    console.error("Upload error:", err);
                    showUploadResultModal("generic", `Terjadi kesalahan jaringan saat upload: ${err}`);
                })
                .finally(() => {
                    datasetInput.value = "";
                });
        });
    }

    // ── Validation Overlay ───────────────────────────────────────────
    function showValidationOverlay() {
        // Remove existing if any
        hideValidationOverlay();
        const overlay = document.createElement("div");
        overlay.id = "validation-overlay";
        overlay.innerHTML = `
            <div style="
                position: fixed; inset: 0; z-index: 200;
                background: rgba(0,0,0,0.85); backdrop-filter: blur(8px);
                display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 24px;
            ">
                <div style="
                    width: 56px; height: 56px; border-radius: 50%;
                    border: 3px solid rgba(251,146,60,0.3); border-top-color: #fb923c;
                    animation: spin 0.8s linear infinite;
                "></div>
                <p style="
                    color: #fb923c; font-size: 18px; font-weight: 700;
                    letter-spacing: 0.05em; text-transform: uppercase;
                ">Memverifikasi Integritas Data...</p>
                <p style="color: #94a3b8; font-size: 13px;">Mendeteksi delimiter, validasi struktur, dan pengecekan range collapse</p>
            </div>
            <style>
                @keyframes spin { to { transform: rotate(360deg); } }
            </style>
        `;
        document.body.appendChild(overlay);
    }

    function hideValidationOverlay() {
        const existing = document.getElementById("validation-overlay");
        if (existing) existing.remove();
    }

    // ── Upload Result Modal ──────────────────────────────────────────
    function showUploadResultModal(type, message, expected, received, corruptRows) {
        // Remove existing
        const existing = document.getElementById("upload-result-modal");
        if (existing) existing.remove();

        let borderColor, bgColor, iconBg, iconColor, icon, title, accentGlow;

        if (type === "success") {
            borderColor = "rgba(34,197,94,0.5)";
            bgColor = "rgba(34,197,94,0.05)";
            iconBg = "rgba(34,197,94,0.2)";
            iconColor = "#22c55e";
            icon = "check_circle";
            title = "Upload Berhasil!";
            accentGlow = "0 0 40px rgba(34,197,94,0.15)";
        } else if (type === "structure") {
            borderColor = "rgba(239,68,68,0.5)";
            bgColor = "rgba(239,68,68,0.05)";
            iconBg = "rgba(239,68,68,0.2)";
            iconColor = "#ef4444";
            icon = "error";
            title = "Validasi Struktur Gagal";
            accentGlow = "0 0 40px rgba(239,68,68,0.15)";
        } else if (type === "integrity") {
            borderColor = "rgba(251,146,60,0.5)";
            bgColor = "rgba(251,146,60,0.05)";
            iconBg = "rgba(251,146,60,0.2)";
            iconColor = "#fb923c";
            icon = "warning";
            title = "Integritas Data Bermasalah";
            accentGlow = "0 0 40px rgba(251,146,60,0.15)";
        } else {
            borderColor = "rgba(239,68,68,0.5)";
            bgColor = "rgba(239,68,68,0.05)";
            iconBg = "rgba(239,68,68,0.2)";
            iconColor = "#ef4444";
            icon = "error";
            title = "Upload Gagal";
            accentGlow = "0 0 40px rgba(239,68,68,0.15)";
        }

        // Build extra detail HTML
        let detailHTML = "";
        if (type === "structure" && expected && received) {
            detailHTML = `
                <div style="margin-top:16px; padding:12px; background:rgba(0,0,0,0.4); border-radius:8px; border:1px solid rgba(255,255,255,0.05); font-size:12px; font-family:monospace; max-height:160px; overflow-y:auto;">
                    <div style="color:#94a3b8; margin-bottom:8px;"><strong style="color:#ef4444;">Diterima (${received.length} kolom):</strong> ${received.join(', ')}</div>
                    <div style="color:#94a3b8;"><strong style="color:#22c55e;">Diharapkan (${expected.length} kolom):</strong> ${expected.join(', ')}</div>
                </div>
            `;
        }

        const btnLabel = type === "success" ? "Tutup" : "Tutup & Perbaiki File";
        const btnColor = type === "success" ? "#22c55e" : iconColor;

        const modal = document.createElement("div");
        modal.id = "upload-result-modal";
        modal.innerHTML = `
            <div style="
                position: fixed; inset: 0; z-index: 200;
                background: rgba(0,0,0,0.85); backdrop-filter: blur(8px);
                display: flex; align-items: center; justify-content: center; padding: 16px;
                animation: fadeIn 0.2s ease-out;
            ">
                <div style="
                    background: #1a1a1a; border: 1px solid ${borderColor};
                    border-radius: 16px; max-width: 520px; width: 100%; padding: 32px;
                    box-shadow: ${accentGlow}; text-align: center;
                    animation: scaleIn 0.25s ease-out;
                ">
                    <div style="
                        width: 64px; height: 64px; border-radius: 50%;
                        background: ${iconBg}; display: flex; align-items: center; justify-content: center;
                        margin: 0 auto 20px;
                    ">
                        <span class="material-symbols-outlined" style="font-size:36px; color:${iconColor};">${icon}</span>
                    </div>
                    <h3 style="color:white; font-size:20px; font-weight:800; margin-bottom:12px;">${title}</h3>
                    <p style="color:#cbd5e1; font-size:14px; line-height:1.6;">${message}</p>
                    ${detailHTML}
                    <button onclick="document.getElementById('upload-result-modal').remove();" style="
                        margin-top: 24px; padding: 12px 32px;
                        background: ${btnColor}; color: white; border: none; border-radius: 10px;
                        font-weight: 700; font-size: 14px; cursor: pointer;
                        transition: opacity 0.2s;
                    " onmouseover="this.style.opacity='0.85'" onmouseout="this.style.opacity='1'">${btnLabel}</button>
                </div>
            </div>
            <style>
                @keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
                @keyframes scaleIn { from { transform: scale(0.9); opacity: 0; } to { transform: scale(1); opacity: 1; } }
            </style>
        `;
        document.body.appendChild(modal);
    }

    // Call admin data fetch if on admin page
    if (document.getElementById("dataTableBody")) {
        fetchAdminData(1);
    }
});

/* ADMIN PAGE PAGINATION */
let adminCurrentPage = 1;
const adminLimit = 10;

function fetchAdminData(page = 1) {
    const tableBody = document.getElementById("dataTableBody");
    const tableInfo = document.getElementById("table-info");

    if (!tableBody) return; // Not on admin page

    adminCurrentPage = page;

    fetch(`/admin/data?page=${page}&limit=${adminLimit}`)
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                renderAdminTable(data.data);
                updateAdminPagination(data.total, data.page, data.per_page);
            } else {
                tableBody.innerHTML = `<tr><td colspan="7" class="px-6 py-4 text-center text-slate-400 text-sm">${data.message || 'Error loading data.'}</td></tr>`;
                if (tableInfo) tableInfo.textContent = "Showing 0 of 0 entries";
            }
        })
        .catch(err => {
            console.error("Error fetching admin data:", err);
            tableBody.innerHTML = `<tr><td colspan="7" class="px-6 py-4 text-center text-slate-400 text-sm">Network error.</td></tr>`;
        });
}

function renderAdminTable(data) {
    const tableBody = document.getElementById("dataTableBody");
    if (!tableBody) return;

    tableBody.innerHTML = "";
    if (!data || data.length === 0) {
        tableBody.innerHTML = `<tr><td colspan="7" class="px-6 py-4 text-center text-slate-400 text-sm">No data available.</td></tr>`;
        return;
    }

    data.forEach((item, index) => {
        const tr = document.createElement("tr");
        tr.className = "hover:bg-white/5 transition-colors border-b border-white/5";

        // Use available keys or placeholders
        const numId = (adminCurrentPage - 1) * adminLimit + index + 1;
        const name = item.nama_tempat || item.name || "-";
        const category = item.jenis_masakan || item.category || "-";
        const location = item.kecamatan || item.alamat || item.address || "-";
        const rating = item.rating != null ? item.rating : 0;
        const reviews = item.jumlah_review || item.reviews || 0;

        tr.innerHTML = `
            <td class="px-6 py-4 font-mono text-primary text-sm">#${numId}</td>
            <td class="px-6 py-4 text-sm font-medium">${name}</td>
            <td class="px-6 py-4 text-sm text-slate-400">${category}</td>
            <td class="px-6 py-4 text-sm text-slate-400">${location}</td>
            <td class="px-6 py-4 text-sm"><span class="text-yellow-500">&#9733;</span> ${rating}</td>
            <td class="px-6 py-4 text-sm text-slate-400">${reviews}</td>
            <td class="px-6 py-4 text-xs font-mono text-slate-500">Updated</td>
        `;
        tableBody.appendChild(tr);
    });
}

function updateAdminPagination(total, page, perPage) {
    const tableInfo = document.getElementById("table-info");
    const btnPrev = document.getElementById("btn-prev-page");
    const btnNext = document.getElementById("btn-next-page");
    const paginationNumbers = document.getElementById("pagination-numbers");

    if (tableInfo) {
        const start = total === 0 ? 0 : (page - 1) * perPage + 1;
        const end = Math.min(page * perPage, total);
        tableInfo.textContent = `Showing ${start} to ${end} of ${total} entries`;
    }

    const totalPages = Math.ceil(total / perPage);

    if (btnPrev) {
        btnPrev.disabled = page <= 1;
        btnPrev.onclick = () => fetchAdminData(page - 1);
    }

    if (btnNext) {
        btnNext.disabled = page >= totalPages;
        btnNext.onclick = () => fetchAdminData(page + 1);
    }

    if (paginationNumbers) {
        paginationNumbers.innerHTML = "";
        let startPage = Math.max(1, page - 2);
        let endPage = Math.min(totalPages, page + 2);
        if (totalPages > 5) {
            if (page <= 3) { endPage = 5; }
            if (page >= totalPages - 2) { startPage = totalPages - 4; }
        }
        for (let i = startPage; i <= endPage; i++) {
            const span = document.createElement("span");
            span.className = `w-6 h-6 flex items-center justify-center rounded text-[10px] font-bold cursor-pointer transition-colors ${i === page ? 'bg-primary text-white' : 'hover:bg-white/10 text-slate-300'}`;
            span.textContent = i;
            if (i !== page) {
                span.onclick = () => fetchAdminData(i);
            }
            paginationNumbers.appendChild(span);
        }
    }
}

function runAdminAction(url, label) {
    const panel = document.getElementById("admin-status-panel");
    const output = document.getElementById("admin-status-output");

    if (!panel || !output) {
        console.error("Panel admin tidak ditemukan di HTML.");
        return;
    }

    panel.classList.remove("hidden");
    output.textContent = `Menjalankan ${label}... mohon tunggu sebentar.`;

    fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
    })
        .then((res) => res.json())
        .then((data) => {
            if (data.success) {
                let text = `${label} berhasil.\n\nPesan: ${data.message}\n`;
                if (data.stats) {
                    text += "\n-- Statistik --\n";
                    for (const [key, value] of Object.entries(data.stats)) {
                        text += `  ${key}: ${JSON.stringify(value)}\n`;
                    }
                }
                output.textContent = text;

                // If the action was Preprocessing, reload the data table
                if (url.includes('preprocess') && typeof fetchAdminData === 'function') {
                    fetchAdminData(1);
                }
            } else {
                output.textContent = `${label} gagal.\n\n${data.message || "Error tidak diketahui."}`;
            }
        })
        .catch((err) => {
            output.textContent = `Terjadi kesalahan jaringan:\n${err}`;
            console.error("Admin Action Error:", err);
        });
}
