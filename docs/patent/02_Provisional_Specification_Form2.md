# PROVISIONAL SPECIFICATION
*(Under Section 10 of The Patents Act, 1970 and Rule 13 of The Patents Rules, 2003 — FORM 2)*

---

## 1. TITLE OF THE INVENTION
**SYSTEM AND COMPUTER-IMPLEMENTED METHOD FOR SPATIAL-VISUAL DOCUMENT RECONSTRUCTION, MULTI-TIER SEMANTIC ONTOLOGY LINKING, AND HIERARCHICAL CONSTRAINED RESOURCE OPTIMIZATION**

---

## 2. PREAMBLE TO THE DESCRIPTION
The following specification describes the invention:

---

## 3. FIELD OF THE INVENTION
The present invention relates generally to automated document intelligence and multi-objective resource optimization systems. More particularly, the present invention relates to a computer-implemented system and method for converting optically degraded, multi-column physical transaction records into structured semantic ledgers via spatial-visual transformers, resolving noisy domain abbreviations through a multi-tier semantic ontology cascade, and performing regime-aware hierarchical expenditure forecasting, explainable multivariate anomaly attribution, and linear-programming-based nutritional gap optimization.

---

## 4. BACKGROUND OF THE INVENTION
Physical thermal receipts issued at retail points of sale represent rich, itemized records linking household financial outflows with chemical and nutritional consumption. However, converting raw mobile camera captures of physical receipts into accurate, actionable intelligence presents severe technical challenges:

1. **Optical Degradation and Geometric Distortion:** Camera-captured receipts frequently exhibit folds, low-contrast thermal fading, uneven ambient lighting, sensor noise, and perspective skew. Direct application of Optical Character Recognition (OCR) yields high character error rates and merged tokens (e.g., `"NET0$"` or `"1MILK"`).
2. **Multi-Column Spatial Ambiguity:** Retail receipts organize quantities, item descriptions, unit rates, discounts, and line totals across disparate horizontal columns. Conventional 1D text parsers or sequence-only language models fail to preserve horizontal row alignment, misassociating prices with unrelated items.
3. **Speed vs. Spatial Grounding Trade-off:** Existing OCR-free end-to-end document transformers (such as VisionEncoderDecoder Donut architectures) incur high CPU latency and discard explicit 2D word-level bounding boxes, preventing geometric post-processing and visual auditability.
4. **POS Abbreviation Mismatch:** Retail line-item strings are heavily truncated (`"TATASLT 1KG"`, `"AMUL TAZA MLK"`) or localized (`"Dahi"`, `"Poha"`), causing exact string queries against standardized nutritional databases to fail.
5. **Early-Period Bulk Distortion & Opaque Analytics:** Conventional linear run-rate financial projections severely overestimate monthly spend when infrequent bulk staples (e.g., grains, cooking oils) are purchased early in a billing cycle. Similarly, univariate anomaly rules miss multivariate category co-occurrence anomalies, while black-box isolation models lack human-interpretable attribution.

Accordingly, there exists a need for a unified, computationally efficient system that bridges spatial document reconstruction, multi-tier semantic ontology matching, adaptive hierarchical forecasting, and constrained prescriptive optimization.

---

## 5. SUMMARY OF THE INVENTION
An objective of the present invention is to overcome the aforementioned technical limitations by providing a modular, end-to-end computer-implemented system (**PANTRIX**) comprising:

* **A Vision Ingestion & Spatial-Visual Document Reconstruction Engine (`100`):** Processes raw image/PDF inputs through an 8-stage optical normalization chain (`102`), extracts text tokens and 2D bounding polygons via DBNet/CRNN OCR (`104`), repairs merged tokens proportionally by character length (`106`), classifies tokens into semantic receipt categories via a fine-tuned multimodal transformer (`108`) fusing text, 2D spatial embeddings, and $16 \times 16$ visual patches, applies domain heuristic overrides (`110`), and aligns multi-column rows via Y-axis centroid clustering (`112`).
* **A Three-Tier Semantic Ontology Resolution Engine (`200`):** Resolves extracted item strings to canonical food records across cascading tiers: database trigram indexing (`pg_trgm`) (`202`), token-level fuzzy Jaccard and sequence matching (`204`), and 384-dimensional Sentence-BERT (`all-MiniLM-L6-v2`) cosine similarity (`206`) guarded by non-food and dietary-category filters (`208`).
* **A Regime-Aware Hierarchical Forecaster & Explainable Anomaly Engine (`300`):** Dynamically classifies categories into *High-Frequency Perishables* versus *Lumpy Bulk Staples* using empirical inter-purchase intervals (`302`), forecasts monthly expenditure by blending hierarchical component projections with a **Damped Holt Exponential Smoothing** prior (`304`) via $\sqrt{d/D}$ empirical shrinkage (`306`), computes distribution-free **80% conformal/MAD prediction intervals** (`308`), decomposes multi-month trends via **STL + LOESS + MAD** (`310`), and detects/attributes multivariate category anomalies via **Isolation Forest + TreeSHAP** (`312`).
* **A Personalized Trajectory Forecaster & Linear Programming Optimizer (`400`):** Computes household-normalized personalized nutritional targets via Mifflin-St Jeor equations (`402`), predicts weekly nutrient drift via **Time-Decayed Weighted Ridge Regression** (`404`), and solves a **HiGHS Constrained Linear Program** (`406`) over candidate food records respecting dietary and allergen constraints to output minimum-cost basket additions.

---

## 6. BRIEF DESCRIPTION OF THE DRAWINGS
* **FIG. 1** illustrates the overall end-to-end system block diagram connecting client capture device, API orchestration, spatial-visual AI microservice, relational storage, and analytical engines.
* **FIG. 2** illustrates the 8-stage image preprocessing, proportional token repair, LayoutLMv3 multimodal fusion, and Y-axis centroid row clustering pipeline (`100`–`114`).
* **FIG. 3** illustrates the 3-tier cascading semantic product matching waterfall (`200`–`208`).
* **FIG. 4** illustrates the dual-track Hierarchical Empirical Shrinkage Spending Forecaster and Conformal Uncertainty module (`300`–`308`), alongside the Time-Decayed Weighted Ridge & HiGHS Linear Programming Prescriptive Optimizer (`400`–`408`).

---

## 7. DETAILED DESCRIPTION OF THE INVENTION

### 7.1 Vision Ingestion & Spatial-Visual Document Reconstruction (`100`)
Referring to **FIG. 1** and **FIG. 2**, an input transaction image or digital PDF (`101`) is classified by input format (`102`). Native digital PDFs undergo fast vector text extraction (`PyMuPDF`), bypassing raster OCR. Camera-captured images traverse an 8-stage preprocessing sequence (`103`):
1. Raw RGB intake and EXIF orientation normalization;
2. Color desaturation to single-channel greyscale;
3. Contrast Limited Adaptive Histogram Equalization (**CLAHE**) to equalize uneven thermal illumination;
4. Bilateral/non-local denoising to suppress paper grain;
5. Unsharp-mask kernel sharpening;
6. Canny edge detection;
7. Ramer-Douglas-Peucker quadrilateral contour approximation selecting the primary four-corner receipt boundary; and
8. Four-point homography perspective projective transformation to flatten the document.

The flattened image is processed by an optical detection and recognition engine (`104`, comprising DBNet text polygon detection and CRNN-CTC sequence recognition) to produce raw text tokens $t_i$ and pixel coordinates $(x_0, y_0, x_1, y_1)$.

To prevent optical merging errors from corrupting sub-word tokenization, a `TokenCleaner` module (`106`) decomposes fused alphanumeric expressions (e.g., `"1MILK"` $\rightarrow$ `"1"`, `"MILK"`; `"NET0$"` $\rightarrow$ `"NET"`, `"@"`, `"$"`) and redistributes horizontal bounding-box coordinates proportionally to substring character length:
$$x_{\text{end}, k} = x_{\text{start}, k} + (x_1 - x_0) \cdot \frac{\text{len}(s_k)}{\sum_j \text{len}(s_j)}$$
Coordinates are scaled onto an invariant $[0, 1000] \times [0, 1000]$ grid.

The normalized tokens, 2D layout boxes, and $16 \times 16$ linear image patch projections are summed into unified embeddings inside a fine-tuned multimodal encoder-only transformer (`108`, LayoutLMv3 fine-tuned on 22 CORD semantic classes). First-subtoken pooling assigns a semantic tag (`menu.nm`, `menu.cnt`, `menu.price`, `menu.unitprice`, `sub_total.tax_price`, `total.total_price`, etc.) to each master word. Domain heuristic overrides (`110`) enforce strict date and unit-rate classification (`/kg`, `/lb`, `NET@`, loyalty discounts). Finally, a **Y-axis spatial row clustering engine (`112`)** computes vertical midpoints $Y_{\text{center}, i} = (y_{\min, i} + y_{\max, i}) / 2$ and groups tokens whose vertical centroid lies within tolerance $\tau = 28\text{ px}$ of the cluster's running centroid, sorting within each row by ascending $x_{\min}$ to assemble clean structured line items (`114`).

### 7.2 Three-Tier Cascading Product Ontology Resolution (`200`)
Referring to **FIG. 3**, each extracted line-item name is normalized by stripping packaging units, colors, and Indian retail brand prefixes, and expanded via an abbreviation dictionary. Resolution proceeds sequentially through three tiers:
* **Tier 1 (`202`):** PostgreSQL trigram similarity (`pg_trgm`) indexed lookup ($S_{\text{trgm}} > 0.20$) executed inside the relational engine.
* **Tier 2 (`204`):** Lexical token Jaccard similarity combined with `SequenceMatcher` character similarity (acceptance threshold $\ge 0.45$) for word permutations and OCR typos.
* **Tier 3 (`206`):** Dense 384-dimensional Sentence-BERT (`all-MiniLM-L6-v2`) embedding generation and cosine similarity ranking ($\cos(\theta) \ge 0.40$) to resolve cross-lingual and colloquial synonyms (e.g., `"Dahi"` $\leftrightarrow$ `"Yogurt"`, `"Poha"` $\leftrightarrow$ `"Flattened Rice"`), subject to non-food exclusion and animal-protein cross-category safety guards (`208`).

Matched items link via `food_id` to relational `Nutrition` and `HealthIndicators` (NOVA processing flags, allergens, micronutrients).

### 7.3 Regime-Aware Hierarchical Forecaster & Multivariate XAI (`300`)
Referring to **FIG. 4**, expenditure forecasting and anomaly attribution operate as follows:
1. **Dynamic Regime Partitioning (`302`):** Using historical purchase timestamps per category, the median inter-purchase interval $\Delta \tau_{\text{med}}$ is computed. Categories with $\Delta \tau_{\text{med}} \le 10$ days (or perishable priors when observations $< 3$) are classified as **Perishables**; categories with $\Delta \tau_{\text{med}} > 10$ days are classified as **Bulk Staples**.
2. **Track A (Bottom-Up Current Month Estimate):** Perishable spend is extrapolated by month progress $p = d_{\text{elapsed}} / D$ and shrunk toward historical perishable mean; Staple spend adds only remaining expected restock $\max(0, \bar{S}_{\text{staple}} - S_{\text{curr\_staple}}) \cdot (1 - p)$ to eliminate Day-2 bulk distortion.
3. **Track B (Damped Holt Prior `304`):** Historical completed monthly totals are modeled via **Damped Holt's Linear Exponential Smoothing**:
   $$\ell_t = \alpha y_t + (1 - \alpha)(\ell_{t-1} + \phi b_{t-1}), \quad b_t = \beta(\ell_t - \ell_{t-1}) + (1 - \beta)\phi b_{t-1}, \quad \hat{S}_{\text{prior}} = \ell_t + \phi b_t$$
4. **Empirical Shrinkage & Conformal Band (`306`, `308`):** Track A and Track B are blended using $w = \sqrt{p}$:
   $$\hat{S} = \max\left(S_{\text{actual}},\;\; w \cdot \hat{S}_{\text{TrackA}} + (1 - w) \cdot \hat{S}_{\text{prior}}\right)$$
   Walk-forward historical 1-step residuals yield a distribution-free MAD scale establishing an 80% uncertainty band $[\hat{S}_{\text{low}}, \hat{S}_{\text{high}}]$.
5. **STL Trend & Multivariate Anomaly Attribution (`310`, `312`):** Multi-month trajectories undergo robust **STL (LOESS)** decomposition with MAD 3-sigma outlier detection; category-level basket vectors ($X \in \mathbb{R}^{N \times K}$) are scored by an **Isolation Forest** paired with **TreeSHAP** to generate additive per-category anomaly percentages.

### 7.4 Personalized Trajectory & Prescriptive Linear Programming (`400`)
Personalized daily nutrient targets (`402`) are computed from user anthropometric inputs (`weight`, `height`, `activity_level`, `goals`) via Mifflin-St Jeor TDEE equations and normalized per capita using `household_size`. Receipts in the active 90-day window are grouped into ISO weekly buckets and weighted by exponential recency decay $w_t = e^{-0.25 \cdot \text{age}_t}$. **Weighted Ridge Regression** ($\alpha = 1.5$) estimates per-nutrient drift slopes and next-week intake projections (`404`).

Identified daily deficits $(\text{Gap}_p, \text{Gap}_f, \text{Gap}_c)$ are scaled to a weekly horizon and passed to a **HiGHS Linear Programming Solver (`406`)** over eligible allergen-free records pulled from the relational `FoodItem`/`Nutrition` tables:
$$\min_{x} \sum_{i} c_i x_i \quad \text{subject to} \quad \sum_{i} p_i x_i \ge 7\cdot\text{Gap}_p,\;\; \sum_{i} f_i x_i \ge 7\cdot\text{Gap}_f,\;\; 0 \le x_i \le 5.0$$
yielding the minimum-cost grocery additions (`408`) to close nutritional deficiencies.

---

## 8. EMPIRICAL TECHNICAL ADVANTAGES
* **OCR & Entity Extraction:** `94.10%` normalized character accuracy on SROIE; `94.32%` unified Field F1 in `1.04s` mean CPU latency (`8.0x` faster than Donut baseline `8.3s`).
* **Forecasting Backtest (135 Walk-Forward Folds):** Reduces Day-3 early-month spending WAPE from `320.92%` (naive burn-rate) to `5.98%` (**+98.1% MAE reduction**), overall WAPE from `129.44%` to `4.25%`, achieving **92.6%** empirical coverage on the 80% conformal interval at `143.40 ms` mean CPU latency.
* **Dietary Trajectory (20-User Dietary Shift Simulation):** Time-Decayed Weighted Ridge reduces protein trajectory MAE from `23.48 g/day` (static average) to `8.09 g/day` (**+65.6% error reduction**) at `3.87 ms` latency.
* **Prescriptive Optimization:** HiGHS Linear Programming reduces weekly gap-closing basket cost by `23.6%–38.3%` compared to greedy single-nutrient selection (e.g., Vegetarian `Rs. 96.6/wk` $\rightarrow$ `Rs. 64.2/wk`, Vegan `Rs. 91.6/wk` $\rightarrow$ `Rs. 56.5/wk`) at `8.72 ms` mean solver latency.
