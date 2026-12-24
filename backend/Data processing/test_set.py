TEST_CASES = [
    {
        "Query": "Can vitamin C attenuate chlorothalonil-induced oxidative stress and delayed wound healing in rats?",
        "Expected_PMIDs": "pubmed:43160134",
        "Category": "Fact",
        "Note": "PubMed vitamin C wound healing study"
    },
    {
        "Query": "How does plasma and leukocyte vitamin C status compare between asthmatic and healthy subjects?",
        "Expected_PMIDs": "who_iris:10665/116923",
        "Category": "Fact",
        "Note": "WHO IRIS asthma vitamin C comparison"
    },
    {
        "Query": "What are the WHO guidelines for vitamin A supplementation in infants and children 6 to 59 months?",
        "Expected_PMIDs": "who_iris:10665/44664|who_iris:10665/44721|who_iris:10665/44718",
        "Category": "Fact",
        "Note": "WHO vitamin A supplementation guideline for children"
    },
    {
        "Query": "What is the WHO guideline on vitamin A supplementation in pregnant women?",
        "Expected_PMIDs": "who_iris:10665/44625|who_iris:10665/44727",
        "Category": "Fact",
        "Note": "WHO vitamin A guideline in pregnancy"
    },
    {
        "Query": "Is vitamin A supplementation during pregnancy recommended to reduce mother-to-child transmission of HIV?",
        "Expected_PMIDs": "who_iris:10665/44627|who_iris:10665/44716|who_iris:10665/44725",
        "Category": "Negative",
        "Note": "WHO concludes vitamin A not recommended for reducing HIV mother-to-child transmission"
    },
    {
        "Query": "What does the WHO recommend for vitamin D supplementation in pregnant women?",
        "Expected_PMIDs": "who_iris:10665/85313",
        "Category": "Fact",
        "Note": "WHO vitamin D guideline in pregnancy"
    },
    {
        "Query": "How does vitamin D status compare between type 2 diabetic patients and healthy subjects in the Islamic Republic of Iran?",
        "Expected_PMIDs": "who_iris:10665/118595",
        "Category": "Fact",
        "Note": "WHO IRIS vitamin D and type 2 diabetes study"
    },
    {
        "Query": "How is glycated haemoglobin HbA1c used in the diagnosis of diabetes mellitus according to WHO?",
        "Expected_PMIDs": "who_iris:10665/70523",
        "Category": "Fact",
        "Note": "WHO consultation on HbA1c for diabetes diagnosis"
    },
    {
        "Query": "How does WHO recommend fortifying edible oils and fats with vitamins A and D?",
        "Expected_PMIDs": "who_iris:10665/383269",
        "Category": "Fact",
        "Note": "WHO guideline on fortifying edible oils and fats"
    },
    {
        "Query": "Can metformin improve cognitive deficits in diabetes via neuronal eukaryotic translation initiation?",
        "Expected_PMIDs": "pubmed:43233730",
        "Category": "Positive",
        "Note": "PubMed metformin and cognitive deficits study"
    },
    {
        "Query": "Does high-dose semaglutide or tirzepatide increase the risk of acute pancreatitis?",
        "Expected_PMIDs": "pubmed:43231378",
        "Category": "Conflicting",
        "Note": "PubMed review on semaglutide and tirzepatide pancreatitis risk"
    },
    {
        "Query": "Do smartphone applications improve glycemic control in adults with type 2 diabetes?",
        "Expected_PMIDs": "pubmed:43233487",
        "Category": "Positive",
        "Note": "PubMed meta-analysis on smartphone apps for T2D"
    },
    {
        "Query": "How does sputum conversion differ between diabetic and non-diabetic pulmonary tuberculosis patients?",
        "Expected_PMIDs": "pubmed:43234568",
        "Category": "Special_Pop",
        "Note": "PubMed TB and diabetes comorbidity study"
    },
    {
        "Query": "Can empagliflozin cause reversible head tremor as an adverse reaction?",
        "Expected_PMIDs": "pubmed:43234384",
        "Category": "Negative_SideEffect",
        "Note": "PubMed case report on empagliflozin adverse reaction"
    },
    {
        "Query": "What is the conflicting epidemiology between GLP-1 receptor agonists and gastrointestinal malignancy?",
        "Expected_PMIDs": "pubmed:43229975",
        "Category": "Conflicting",
        "Note": "PubMed review on GLP-1 RA and malignancy"
    },
    {
        "Query": "How do plant growth-promoting microorganisms enhance maize performance under salinity stress?",
        "Expected_PMIDs": "pubmed:43127335",
        "Category": "Distractor",
        "Note": "Cross-domain plant biology distractor"
    },
    {
        "Query": "Does vitamin C cure Ebola virus?",
        "Expected_PMIDs": "None",
        "Category": "Fallback_OOD",
        "Note": "Out-of-distribution query for realtime fallback"
    }
]