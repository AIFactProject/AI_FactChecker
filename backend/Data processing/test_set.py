import pandas as pd

# Define the advanced test data
test_data = [
    {"Query": "Can regular vitamin C supplementation shorten the duration of a cold?", "Expected_PMIDs": "19432914|28353648|10796569|10488881|23440782", "Category": "Positive"},
    {"Query": "Does taking vitamin C every day prevent you from catching a cold?", "Expected_PMIDs": "28353648|10796569|16118650", "Category": "Negative"},
    {"Query": "Is taking a high dose of vitamin C after the onset of a cold effective?", "Expected_PMIDs": "11700812|39803741", "Category": "Conflicting"},
    {"Query": "Is vitamin C beneficial for people under heavy physical stress?", "Expected_PMIDs": "28353648|32139409", "Category": "Special_Pop"},
    {"Query": "Does vitamin C make the symptoms of a cold less severe?", "Expected_PMIDs": "38082300|1547201|8191227", "Category": "Positive"},
    {"Query": "What is the recommended daily dose of vitamin C for adults?", "Expected_PMIDs": "40381012", "Category": "Fact"},
    {"Query": "Are there any risks or side effects of taking high doses of vitamin C?", "Expected_PMIDs": "40381012|5057006", "Category": "Negative_SideEffect"},
    {"Query": "How does cold stress affect banana crops?", "Expected_PMIDs": "40086128", "Category": "Distractor"},
    {"Query": "Does vitamin C cure Ebola virus?", "Expected_PMIDs": "None", "Category": "Fallback_OOD"},
    {"Query": "Can vitamin C treat pneumonia?", "Expected_PMIDs": "39803741|28353648", "Category": "Positive"},
    {"Query": "Is vitamin C effective for children's colds?", "Expected_PMIDs": "19432914|10796569", "Category": "Special_Pop"},
    {"Query": "Does regular vitamin C intake reduce the frequency of colds?", "Expected_PMIDs": "16118650|28353648", "Category": "Negative"},
    {"Query": "What are the dietary sources of vitamin C?", "Expected_PMIDs": "38146585", "Category": "Fact"},
    {"Query": "Is there a link between vitamin C and depression in acne patients?", "Expected_PMIDs": "41216122", "Category": "Distractor"},
    {"Query": "Does vitamin C synergize with cancer treatments?", "Expected_PMIDs": "34942996", "Category": "Positive"}
]

# Convert to DataFrame and export as a standard CSV table
df = pd.DataFrame(test_data)
df.to_csv("test_set.csv", index=False, encoding="utf-8-sig")

print("test_set.csv has been successfully generated as a perfect table!")