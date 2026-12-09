from typing import List, Optional
from .schemas import EvidenceChunk

MOCK_VITAMIN_D_CHUNKS: List[EvidenceChunk] = [
    EvidenceChunk(
        chunk_id="pmid_99900001_noise",
        text=(
            "Daily supplementation with 1,000 IU of Vitamin D3 combined with calcium carbonate "
            "improves bone mineral density and reduces hip fracture risk in postmenopausal women "
            "diagnosed with osteoporosis."
        ),
        source_org="PubMed / Osteoporosis Int",
        url="https://pubmed.ncbi.nlm.nih.gov/00000001/",
        pub_date="2020-03",
        study_type="Meta-Analysis",
        hybrid_score=0.76,  # High vector score because it mentions "Vitamin D"!
    ),
    EvidenceChunk(
        chunk_id="pmid_99900002_noise",
        text=(
            "Aged garlic extract taken over 12 weeks produces a modest reduction in systolic "
            "blood pressure among patients with uncontrolled stage 1 hypertension."
        ),
        source_org="PubMed / Nutrition Reviews",
        url="https://pubmed.ncbi.nlm.nih.gov/00000002/",
        pub_date="2021-08",
        study_type="Systematic Review",
        hybrid_score=0.61,
    ),
    EvidenceChunk(
        chunk_id="who_sleep_noise",
        text=(
            "Adults aged 18 to 64 are recommended to maintain consistent sleep schedules of 7 to 9 hours "
            "per night and limit blue-light screen exposure one hour before bedtime."
        ),
        source_org="WHO Public Health",
        url="https://www.who.int/",
        pub_date="2022-01",
        study_type="Public Guideline",
        hybrid_score=0.52,
    ),
    EvidenceChunk(
        chunk_id="pmid_36070894_c1",
        text=(
            "In the CORONAVIT phase 3 randomized controlled trial involving 6,200 UK adults, "
            "implementation of a test-and-treat approach to vitamin D supplementation (800 IU/day or 3,200 IU/day) "
            "over six months was not associated with a reduction in the risk of all-cause acute respiratory "
            "tract infection or swab-test-confirmed COVID-19 compared with no offer of supplementation."
        ),
        source_org="PubMed / BMJ",
        url="https://pubmed.ncbi.nlm.nih.gov/36070894/",
        pub_date="2022-09",
        study_type="Randomized Controlled Trial",
        hybrid_score=0.94,
    ),
    EvidenceChunk(
        chunk_id="pmid_36070895_c1",
        text=(
            "A large quadruple-blinded randomized placebo-controlled trial in Norway with 34,601 adults "
            "evaluated daily supplementation with cod liver oil (containing 400 IU vitamin D) for up to six months. "
            "Supplementation did not reduce the incidence of SARS-CoV-2 infection, serious COVID-19, "
            "or other acute respiratory infections compared with placebo."
        ),
        source_org="PubMed / BMJ",
        url="https://pubmed.ncbi.nlm.nih.gov/36070895/",
        pub_date="2022-09",
        study_type="Randomized Controlled Trial",
        hybrid_score=0.91,
    ),
    EvidenceChunk(
        chunk_id="pmid_33595634_c1",
        text=(
            "In a multicenter, double-blind, randomized, placebo-controlled trial of 240 hospitalized patients "
            "with moderate to severe COVID-19, administration of a single high oral dose of 200,000 IU of vitamin D3 "
            "significantly increased serum 25-hydroxyvitamin D levels but did not significantly reduce hospital "
            "length of stay, mortality, or ICU admission compared with placebo."
        ),
        source_org="PubMed / JAMA",
        url="https://pubmed.ncbi.nlm.nih.gov/33595634/",
        pub_date="2021-02",
        study_type="Randomized Controlled Trial",
        hybrid_score=0.88,
    ),
    EvidenceChunk(
        chunk_id="who_nih_vitd_g1",
        text=(
            "Current public health and clinical treatment guidelines from the WHO and NIH state that there is "
            "insufficient evidence to recommend either for or against the use of vitamin D for the prevention "
            "or treatment of COVID-19. Taking excessively high doses of vitamin D above the tolerable upper intake "
            "level (4,000 IU/day for adults) can cause vitamin D toxicity and hypercalcemia."
        ),
        source_org="WHO / NIH Clinical Guidelines",
        url="https://www.who.int/emergencies/diseases/novel-coronavirus-2019/advice-for-public/myth-busters",
        pub_date="2023-06",
        study_type="Public Guideline",
        hybrid_score=0.85,
    ),
    EvidenceChunk(
        chunk_id="pmid_34029377_c1",
        text=(
            "Several observational studies have reported an association between low baseline serum vitamin D "
            "levels and higher rates of SARS-CoV-2 positivity or severe illness. However, observational data "
            "cannot establish causality due to confounding factors such as age, obesity, and underlying chronic illness, "
            "and do not demonstrate that high-dose supplementation prevents infection in the general population."
        ),
        source_org="PubMed / Cochrane Review",
        url="https://pubmed.ncbi.nlm.nih.gov/34029377/",
        pub_date="2021-05",
        study_type="Systematic Review",
        hybrid_score=0.79,
    ),
]


MOCK_FALLBACK_CHUNKS = [
    EvidenceChunk(
        chunk_id="pmid_31137991_fallback",
        text=(
            "In a randomized, double-masked, placebo-controlled crossover study of 34 healthy volunteers, "
            "consuming 32 oz of caffeinated energy drinks containing caffeine and taurine significantly "
            "prolonged the QTc interval and increased systolic and diastolic blood pressure, indicating "
            "elevated risk of cardiac arrhythmias, though acute myocardial infarction in healthy adults "
            "remains rare and typically involves excessive intake or underlying cardiovascular conditions."
        ),
        source_org="PubMed / JAHA",
        url="https://pubmed.ncbi.nlm.nih.gov/31137991/",
        pub_date="2019-05",
        study_type="Randomized Controlled Trial",
        hybrid_score=0.87,
    )
]


def mock_retrieve_evidence(
    claim: str,
    entities: Optional[List[str]] = None,
    top_k: int = 25,
    use_web_fallback: bool = False,
):
    """
    Simulates Person 1's hybrid retriever plus live web/PubMed fallback.
    When Person 1 finishes Part 1, swap this function with their real retriever.
    """
    mode = "LIVE WEB/PUBMED FALLBACK" if use_web_fallback else "LOCAL VECTOR DB"
    print(f"[Mock Retriever | {mode}] Query: '{claim}' | Entities: {entities}")

    if use_web_fallback:
        return (MOCK_FALLBACK_CHUNKS + MOCK_VITAMIN_D_CHUNKS)[:top_k]
    return MOCK_VITAMIN_D_CHUNKS[:top_k]