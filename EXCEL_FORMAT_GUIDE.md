# Excel Format Guide for ART/Team Iteration Performance

## Required Column Structure

Your Excel file MUST have the following columns (in any order):

| Column Name | Description | Example |
|---|---|---|
| `ART` | Agile Release Train name | "Conveyence", "Plan N Prepare", "Run N Close" |
| `Teams` or `Team` | Team name | "Sentinels", "Orbitals", "Phoenix" |
| `Iteration1_Committed` | Stories committed in Iteration 1 | 23, 15, 24 |
| `Iteration1_Completed` | Stories completed in Iteration 1 | 23, 20, 30 |
| `Iteration2_Committed` | Stories committed in Iteration 2 | 24, 25, 26 |
| `Iteration2_Completed` | Stories completed in Iteration 2 | 33, 34, 35 |

## ❌ What NOT to Include

- **Date/Range columns** like "Iteration 1 Date: Apr 1 – Apr 14" (skip these!)
- Extra metadata columns that aren't needed
- Headers that span multiple rows

## ✅ Example Excel Format

```
ART                 | Teams                          | Iteration1_Committed | Iteration1_Completed | Iteration2_Committed | Iteration2_Completed
Conveyence          | Sentinels                      | 23                   | 23                   | 24                   | 33
Conveyence          | Orbitals                       | 15                   | 20                   | 25                   | 34
Conveyence          | Demolition                     | 24                   | 30                   | 26                   | 35
Plan N Prepare      | Avengers                       | 35                   | 35                   | 32                   | 25
Plan N Prepare      | RoadRunners                    | 37                   | 37                   | 33                   | 26
Run N Close         | Code Busters - GBRS (BB)       | 41                   | 50                   | 43                   | 45
```

## How to Prepare Your Excel

1. **Start with your current Excel**
2. **Keep only these columns:**
   - ART
   - Teams (or Team)
   - Iteration1_Committed
   - Iteration1_Completed
   - Iteration2_Committed
   - Iteration2_Completed
3. **Remove:**
   - Date range columns
   - Any extra spacing/formatting in headers
4. **Save as .xlsx or .csv**
5. **Upload to the app**

## Troubleshooting

- **Error: "Could not detect 'Team' column"** → Check if your column is named exactly "Team" or "Teams"
- **Error: "Could not detect iteration columns"** → Make sure your columns are named with the exact pattern: `Iteration1_Committed`, `Iteration1_Completed`, etc.
- **File shows columns but won't process** → Make sure all values are numbers (not text with extra spaces)

## Sample Data

Use "Use sample data instead" checkbox to see the app working with sample data (30 teams across 3 ARTs).
