# DRAFT PATENT CLAIMS & ABSTRACT (FOR COMPLETE SPECIFICATION)

> **Note:** Formal legal claims are filed with the **Complete Specification** (within 12 months of the Provisional filing) and refined with an empanelled patent attorney. Each claim is drafted to anchor **technical architecture, data structures, spatial transformations, and constrained hardware/latency efficiency** to satisfy Section 3(k) of the Indian Patents Act, 1970.

---

## DRAFT CLAIMS

**We Claim:**

**1. (Independent System Claim)**  
A computer-implemented system for automated spatial-visual receipt reconstruction, semantic ontology reconciliation, and constrained resource optimization, comprising:
* **(a) a vision ingestion and spatial-visual extraction subsystem (`100`)** configured to:
  * apply contrast-limited adaptive histogram equalization, edge-contour quadrilateral detection, and four-point homography perspective warping to an input receipt image;
  * extract text strings and two-dimensional bounding-box coordinates via a neural text detector and recognizer;
  * split optically merged alphanumeric tokens proportionally by character length to generate recalculated sub-token bounding boxes;
  * classify tokens into semantic receipt entity tags using a multimodal encoder-only transformer fusing sub-word embeddings, scaled 2D spatial layout embeddings, and $16 \times 16$ visual patch projections; and
  * group classified tokens into structured line-item rows using Y-axis vertical centroid clustering within a predefined pixel tolerance;
* **(b) a cascading three-tier semantic product matcher (`200`)** stored in a relational database and configured to link normalized item strings to canonical food and nutrient records sequentially via database trigram indexing, token-level fuzzy Jaccard and sequence matching, and 384-dimensional dense sentence-transformer vector cosine similarity subject to dietary and non-food exclusion filters;
* **(c) a regime-aware hierarchical expenditure forecaster (`300`)** configured to dynamically partition categories into frequent perishables and lumpy bulk staples from empirical inter-purchase intervals, compute a damped exponential smoothing historical prior, blend current-month component projections with the historical prior via time-progress shrinkage, and generate distribution-free uncertainty bounds from historical walk-forward residuals; and
* **(d) a prescriptive nutritional optimization engine (`400`)** configured to forecast weekly nutrient drift via time-decayed weighted Ridge regression and solve a constrained linear program minimizing total purchase cost subject to personalized per-capita nutrient deficit and allergen constraints.

**2. (Independent Method Claim)**  
A computer-implemented method for transforming optically degraded multi-column transaction documents into explainable predictive and prescriptive resource plans, the method comprising steps executed by one or more processors of:
* receiving a transaction document image or vector file;
* normalizing image geometry via homography perspective transformation and extracting text tokens with 2D spatial bounding boxes;
* repairing merged optical tokens with proportional character-width coordinate redistribution and performing multimodal transformer token classification followed by Y-axis centroid spatial row alignment;
* resolving abbreviated line-item descriptions to canonical nutrient entities through a three-tier trigram, fuzzy lexical, and dense vector embedding cascade;
* projecting end-of-period expenditure by decomposing frequent perishable items from bounded bulk staple restocks and shrinking early-period estimates toward a damped Holt historical prior; and
* optimizing corrective grocery additions via a constrained linear programming solver minimizing monetary cost across allergen-filtered food records.

**3. (Dependent — Proportional Token Splitting)**  
The system as claimed in claim 1, wherein the token repair module splits alphanumeric boundaries and distributes bounding-box horizontal extents linearly according to substring character count prior to bounding-box scaling onto a $[0, 1000] \times [0, 1000]$ coordinate lattice.

**4. (Dependent — Y-Axis Spatial Row Clustering & Domain Overrides)**  
The system as claimed in claim 1, wherein the spatial row clustering engine enforces deterministic domain rule overrides for calendric dates, unit-rate denominators, and loyalty discount tokens, and assigns candidate tokens to an active row cluster when vertical centroid distance $|\Delta Y|$ relative to the cluster running mean is at most $28\text{ px}$.

**5. (Dependent — 3-Tier Cascade Thresholds & Safety Guards)**  
The system as claimed in claim 1, wherein the semantic product matcher invokes 384-dimensional Sentence-BERT embeddings only when database trigram similarity ($> 0.20$) and token fuzzy matching ($\ge 0.45$) fail to achieve acceptance, and prevents cross-category animal-protein misassignment via category safety filters.

**6. (Dependent — Dynamic Regime Partitioning & Shrinkage Weight)**  
The system as claimed in claim 1, wherein the regime-aware forecaster dynamically classifies a category as a frequent perishable when its empirical median inter-purchase interval across $\ge 3$ observations is at most 10 days, otherwise classifying it as a lumpy staple, and blends the hierarchical estimate with the damped Holt prior using weight $w = \sqrt{d_{\text{elapsed}} / D}$.

**7. (Dependent — Conformal / MAD Uncertainty Interval)**  
The system as claimed in claim 1, wherein the uncertainty interval module computes absolute 1-step walk-forward forecast errors across historical months and derives an 80% prediction margin from the Median Absolute Deviation (MAD) scaled by $1.4826$.

**8. (Dependent — STL + Isolation Forest + TreeSHAP)**  
The system as claimed in claim 1, further comprising a diagnostic anomaly engine that decomposes multi-month spending via robust Seasonal-Trend decomposition using LOESS (STL), flags residual outliers via MAD 3-sigma testing, and attributes multivariate category-vector anomalies from an Isolation Forest using additive TreeSHAP percentage contributions.

**9. (Dependent — Household-Normalized Weighted Ridge Trajectory)**  
The system as claimed in claim 1, wherein the nutritional trajectory engine computes individualized daily targets via Mifflin-St Jeor metabolic equations, divides purchased nutrient totals by household size, applies exponential recency weights $w_t = e^{-\lambda \cdot \text{age}_t}$ across weekly buckets, and fits L2-regularized Ridge regression to project next-week nutrient intake.

**10. (Dependent — Live Database Linear Programming Optimizer)**  
The system as claimed in claim 1, wherein the prescriptive optimizer dynamically queries eligible whole-food candidates from relational nutrition and historical unit-price tables, filters candidates by user dietary preference and allergen taxonomy, and executes a Simplex/HiGHS linear program capped per item at weekly variety bounds.

---

## ABSTRACT (Under 150 Words)
A computer-implemented system and method for converting optically degraded, multi-column physical transaction receipts into structured nutritional ledgers and explainable predictive-prescriptive decisions. An image preprocessing and OCR stage applies contrast equalization, contour-based homography perspective flattening, and proportional character-width repair of merged optical tokens. A fine-tuned multimodal transformer fuses text tokens, 2D spatial boxes, and $16 \times 16$ visual patches, followed by Y-axis centroid clustering to reconstruct multi-column line items. Abbreviated retail descriptions are mapped to canonical nutritional entities via a three-tier PostgreSQL trigram, fuzzy lexical, and 384-dimensional Sentence-BERT cascade. A hierarchical expenditure forecaster dynamically separates frequent perishables from lumpy bulk staples, blending current pace with a damped Holt prior via empirical shrinkage and conformal MAD intervals, while Isolation Forest and TreeSHAP attribute multivariate anomalies. Finally, time-decayed Ridge regression forecasts weekly nutrient drift, and a constrained linear program computes minimum-cost, allergen-safe dietary additions.
