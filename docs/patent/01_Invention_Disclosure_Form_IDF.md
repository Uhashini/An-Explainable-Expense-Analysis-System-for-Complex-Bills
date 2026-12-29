# INVENTION DISCLOSURE FORM (IDF)
**Submission to:** Intellectual Property Rights (IPR) / Innovation Cell, Amrita Vishwa Vidyapeetham  
**Project Code:** 23CSE498 – Project Phase II (Team No. 74)

---

## 1. Title of the Invention
**System and Computer-Implemented Method for Spatial-Visual Document Reconstruction, Multi-Tier Semantic Ontology Linking, and Hierarchical Constrained Resource Optimization**

---

## 2. Inventors & Guide
| S.No | Name | Role / Register Number | Department |
| :--- | :--- | :--- | :--- |
| 1 | Dr. (Col.) Kumar P. N. | Faculty Guide, Professor | Dept. of CSE |
| 2 | Anand Priyadarshini | Student Inventor (`CB.SC.U4CSE23306`) | Dept. of CSE |
| 3 | Kanishka S | Student Inventor (`CB.SC.U4CSE23328`) | Dept. of CSE |
| 4 | Uhashini N | Student Inventor (`CB.SC.U4CSE23352`) | Dept. of CSE |
| 5 | Banda Vyshnavi Sai | Student Inventor (`CB.SC.U4CSE23712`) | Dept. of CSE |
| 6 | Valikala Tejaswini | Student Inventor (`CB.SC.U4CSE23752`) | Dept. of CSE |

---

## 3. Technical Field of the Invention
Document Image Processing, Multimodal Transformer Architectures, Semantic Entity Resolution, Time-Series Decomposition, Explainable Anomaly Attribution, and Constrained Linear Optimization for Heterogeneous Consumer Transaction Records.

---

## 4. Technical Problem Addressed
Existing consumer transaction and health tracking pipelines suffer from four technical bottlenecks:
1. **Optical Distortion & Column Drift in Thermal Receipts:** Mobile-captured thermal bills contain folds, uneven illumination, dot-matrix noise, and multi-column alignments. Naive sequential OCR scrambles item descriptions with adjacent quantities and unit prices across columns.
2. **Latency vs. Spatial Grounding Trade-off in OCR-Free Transformers:** End-to-end generative VisionEncoderDecoder models (e.g., Donut) exhibit high CPU latency (~13.84s/receipt) and omit 2D token bounding boxes required for downstream audit overlays and geometric row clustering.
3. **Abbreviated Retail Vocabulary Gap:** Point-of-Sale (POS) strings (e.g., `"TATASLT"`, `"AMUL TAZA MLK"`, `"NET0$"`) fail exact database lookups against standardized food composition ontologies (`IFCT`, `USDA`, `OpenFoodFacts`).
4. **Early-Month Bulk Distortion & Non-Explainable Alerts:** Standard run-rate projections explode early in a billing cycle after bulk staple purchases (e.g., grains/oils on Day 2), while univariate spending thresholds fail to detect or explain multivariate category co-occurrence anomalies.

---

## 5. Summary of the Invention (Novel Technical Solution)
The invention provides a unified, four-stage computer-implemented architecture (**PANTRIX**) executable on low-resource CPU/edge-cloud infrastructure:
1. **Optical-to-Spatial Re-Alignment Pipeline (`100`–`114`):** Applies an 8-stage deterministic vision normalization chain (Greyscale, CLAHE, Denoising, Sharpening, Canny Edge, Quadrilateral Contour Extraction, 4-Point Homography Perspective Warp), followed by DBNet/CRNN OCR, proportional character-width splitting of merged tokens (`TokenCleaner`), Multimodal Transformer token classification (`LayoutLMv3` fusing text, 2D coordinates, and $16 \times 16$ visual patches), domain rule overrides, and **Y-axis centroid spatial row clustering ($\Delta Y \le 28\text{ px}$)**.
2. **3-Tier Cascading Ontology Resolver (`200`–`208`):** Maps abbreviated line items to canonical food records using (i) PostgreSQL trigram similarity (`pg_trgm`), (ii) lexical token Jaccard + SequenceMatcher filtering with non-food/protein safety guards, and (iii) 384-dimensional Sentence-BERT (`all-MiniLM-L6-v2`) cosine similarity.
3. **Dynamic Regime Hierarchical Forecaster & Multivariate XAI (`300`–`314`):** Dynamically partitions spending categories into high-frequency *Perishables* vs. lumpy *Bulk Staples* using empirical inter-purchase intervals, blends current pace with a **Damped Holt Exponential Smoothing** prior via empirical shrinkage ($\sqrt{d/D}$), generates an **80% Conformal/MAD uncertainty band**, decomposes long-term drift via **STL + LOESS + MAD**, and attributes multivariate anomalies via **Isolation Forest + TreeSHAP**.
4. **Time-Decayed Dietary Trajectory & Constrained LP Optimizer (`400`–`412`):** Normalizes nutritional density per capita using `household_size` and Mifflin-St Jeor targets, predicts weekly nutrient drift via **Time-Decayed Weighted Ridge Regression**, and solves a **HiGHS Linear Program (`linprog`)** over live catalog candidates to compute minimum-cost, allergen-safe basket corrections.

---

## 6. Section 3(k) Technical Effect & Prior Art Differentiation
* **Compared to Proprietary Vision LLMs (e.g., GPT-4o Vision):** Eliminates per-scan API cost and cloud latency while preserving deterministic 2D token coordinates (`0.930` avg detection confidence).
* **Compared to OCR-Free Donut Baseline:** Achieves **+16.74 percentage point higher Field F1** (`93.66%` vs `76.92%` on comparative eval; `94.32%` unified F1) at **7.2×–8.0× faster CPU inference** (`1.04s–1.92s` vs `8.3s–13.84s`).
* **Compared to Naive Burn-Rate Forecasting:** Reduces simulated early-month (Day 3) WAPE from **320.92% down to 5.98%** (**>98% MAE reduction**) on mixed staple/perishable ledgers.
* **Hardware / Runtime Technical Contribution:** Non-blocking threadpool isolation, lazy tensor initialization, and SQLAlchemy connection-pool recycling enable real-time inference under CPU-constrained serverless hosting.

---

## 7. Prior Disclosure & Readiness Checklist
* [ ] Confirm GitHub repository (`An-Explainable-Expense-Analysis-System-for-Complex-Bills`) and Hugging Face Space (`Uhashini/pantrix-ai-engine`) are set to **Private** prior to filing.
* [ ] Confirm no journal/conference manuscript has been publicly indexed before obtaining the Provisional Application Number.
* [ ] Verify all inventors qualify for **80% fee reduction & Form 18A Expedited Examination** (Educational Institution + Female Inventors).
