---
name: recipe_curation
description: >-
  Use this skill when the user wants to curate, add, or publish a recipe from
  their message into the YoloCookBlob repository. It asks clarifying questions
  about the recipe, categorizes it into the repository's existing categories,
  writes the formatted Markdown recipe file and updates index.md, creates an
  illustrative version of any provided photo in assets/images/ and embeds it,
  and generates a printable 4x6 photo-sized ingredients-only card (PDF & JPEG)
  with a QR code linking to the full blog recipe page.
---

# Recipe Curation (`recipe_curation`)

Curate a recipe from the user's message into `/Users/yolandatiao/1_Repos/YoloCookBlob`,
creating the Markdown recipe page, an illustrative dish image (when a photo is
provided), and a shareable 4×6 printable ingredients-only card (PDF & JPEG)
with a QR code linking to the live blog page.

---

## Step 1: Parse, Scrutinize & Ask Clarifying Questions

Read the recipe details (and inspect any attached/provided picture) from the
user's message. Before or while drafting, **rigorously scrutinize the recipe
for ingredient consistency and step correctness**:

### Ingredient Consistency & Step Correctness Audit
- **1-to-1 ingredient ↔ step check**: Verify that every ingredient listed in
  `## 1. Ingredients` is actually used in `## 2. Steps`, and every ingredient
  referenced in `## 2. Steps` appears in `## 1. Ingredients` with matching
  names, quantities, and units.
- **Dietary & substitution consistency**: If the recipe is dairy-free, vegan,
  gluten-free, etc., ensure the steps use the exact substituted ingredients
  throughout (e.g., "vegan butter" rather than reverting to "butter").
- **Yield, scaling & math check**: Cross-check stated yield/servings against
  ingredient totals and pan/crust counts (e.g., 1 vs. 2 pies, subtotal gram
  weights).
- **Step order & culinary correctness**: Verify oven preheat timing and
  temperature transitions, crust/prep state consistency (e.g., blind-baked vs.
  chilled, whole vs. chopped), missing sub-steps (e.g., mixing a second filling
  or cooling before assembling), and realistic bake times / doneness cues.
- Fix obvious mechanical inconsistencies cleanly, and flag any substantive
  gaps or judgment calls to the user.

### Clarifying Questions to Ask When Needed
- **Yield / servings** (e.g., number of servings, patties, loaves, pies).
- **Category ambiguity** (e.g., `Meals` vs. `Meats`, or which `Baby_Food`
  subcategory: `Carbs`, `Protein`, or `Fiber`).
- **Missing or vague measurements, temperatures, or cooking times** (e.g., oven
  temp, pan size, blind-baking, exact quantities).
- **Special notes or credits** (e.g., brand recommendations, tips,
  substitutions, inspiration/reference links, origin date).
- **Photo handling** (if a photo was provided: whether they want only the
  illustrative version embedded or both the original photo and illustration side
  by side).

> If critical details (like category or key measurements) are missing, ask first
> and wait for the user's reply before writing final files. If everything needed
> to draft is clear, you may proceed and include any remaining polish questions
> in your response.

---

## Step 2: Categorize the Recipe

Match the recipe to one of the existing categories in
`/Users/yolandatiao/1_Repos/YoloCookBlob/index.md` (under `## My Recipes`):

| `index.md` Section (`####`) | Directory | Image Relative Path | `index.md` Link Format |
| :--- | :--- | :--- | :--- |
| Salad | `Salad/` | `../assets/images/` | `- [Recipe Title](Salad/Recipe_Title.md)` |
| Eggs & Seafood | `Egg/` or `Seafood/` | `../assets/images/` | `- [Recipe Title](Egg/Recipe_Title.md)` or `Seafood/...` |
| Poultry | `Poultry/` | `../assets/images/` | `- [Recipe Title](Poultry/Recipe_Title.md)` |
| Meats | `Meats/` | `../assets/images/` | `- [Recipe Title](Meats/Recipe_Title.md)` |
| Meals | `Meals/` | `../assets/images/` | `- [Recipe Title](Meals/Recipe_Title.md)` |
| Snacks | `Snacks/` | `../assets/images/` | `- [Recipe Title](Snacks/Recipe_Title.md)` |
| Sauces & Spreads | `Sauces/` | `../assets/images/` | `- [Recipe Title](Sauces/Recipe_Title.md)` |
| Pickled | `Pickled/` | `../assets/images/` | `- [Recipe Title](Pickled/Recipe_Title.md)` |
| Baked Goods & Sweets | `Baked_or_Sweets/` | `../assets/images/` | `- [Recipe Title](Baked_or_Sweets/Recipe_Title.md)` |
| Breads | `Bread/` | `../assets/images/` | `- [Recipe Title](Bread/Recipe_Title.md)` |
| Baby Food | `Baby_Food/Carbs/`, `Baby_Food/Protein/`, `Baby_Food/Fiber/` | `../../assets/images/` | `- [**[Carb]** Recipe Title](Baby_Food/Carbs/Recipe_Title.md)` (or `**[Protein]**` / `**[Fiber]**`) |

**Filename convention**: `Title_Case_With_Underscores.md` (no spaces or special
punctuation, e.g., `Honey_Garlic_Salmon.md`).

---

## Step 3: Create & Save the Illustrative Image (If a Picture Is Provided)

If the user provided a picture of the dish:

1. Invoke the `image-generator` subagent to create a polished, highly
   appetizing, hand-painted watercolor-and-ink editorial cookbook **illustrative
   version** of the provided dish photo:
   - **Faithfully preserve** intentional decorative shapes, piped designs,
     garnishes, and signature plating details from the photo.
   - Smooth out only **unintentional imperfections** (surface cracks, rough
     patches, uneven edges, stray crumbs, harsh lighting, or background clutter)
     so the food looks bakery-fresh, luscious, and mouthwatering on a clean
     warm-cream background.
2. Save the generated illustration to:
   `/Users/yolandatiao/1_Repos/YoloCookBlob/assets/images/<Recipe_Slug>_illustration.jpg`
   (or `.png`, matching the generated file format).
3. Embed **only** the illustration in Markdown unless the user explicitly asks
   to include the original photo as well.
4. Set the Markdown image annotation / alt text to **the recipe name only**,
   without the word `"Illustration"` (e.g.,
   `![<Recipe Title>](../assets/images/<Recipe_Slug>_illustration.jpg)`).

---

## Step 4: Write the Recipe Markdown & Update `index.md`

### 4.1 Recipe Markdown Format

Create `/Users/yolandatiao/1_Repos/YoloCookBlob/<Category>/<Recipe_Slug>.md`
following the repository's conventions:

```markdown
[Main Page](https://yolanda-ht.github.io/YoloCookBlob/)

# <Recipe Title>
> Origin: MM/DD/YYYY <br>
> Yield: <Yield>

![<Recipe Title>](../assets/images/<Recipe_Slug>_illustration.jpg)

## 1. Ingredients
### 1.1 <Subgroup Name>
- Ingredient name: quantity (notes)

## 2. Steps
### 2.1 <Step Group Name>
- Clear, concise instruction.

## Note:
- Optional tips, storage notes, or substitutions.

## References
- Optional source links.
```

Notes:
- For `Baby_Food/<Subcategory>/`, include `> Category: Baby Food - <Subcategory> <br>`
  in the metadata block and use `../../assets/images/...` for image paths.
- Omit the image line if no picture was provided.
- Omit `### 1.1` / `### 2.1` subheadings if the recipe is simple and has only
  one ingredient list / step list.
- Omit `## Note:` and `## References` if not applicable.

### 4.2 Update `index.md` (Required)

Once the recipe Markdown is written, **always** update
`/Users/yolandatiao/1_Repos/YoloCookBlob/index.md` by adding a link to the new
recipe under the matching `#### <Category>` heading inside `## My Recipes`.

---

## Step 5: Generate the 4×6 Printable Ingredients-Only Card (PDF & JPEG) with QR Code

Run the bundled helper script [generate_recipe_card.py](./scripts/generate_recipe_card.py):

```bash
python3 /Users/yolandatiao/1_Repos/YoloCookBlob/.agents/skills/recipe_curation/scripts/generate_recipe_card.py \
  --md "/Users/yolandatiao/1_Repos/YoloCookBlob/<Category>/<Recipe_Slug>.md"
```

What this script does automatically:
- Parses **only** the title, yield/category metadata, optional dish
  illustration, and the `## 1. Ingredients` section (no cooking steps).
- Derives the full blog recipe URL:
  `https://yolanda-ht.github.io/YoloCookBlob/<Category>/<Recipe_Slug>.html`
  (override with `--url` if needed).
- Generates a crisp inline SVG QR code pointing to that blog URL, embedded
  directly in the ingredients flow under `Scan for Full Recipe & Steps` (no
  extra footer text).
- Renders **both** a single-page **4 in × 6 in** (`288 × 432 pt`)
  photo-printable PDF **and** a high-resolution 4×6 photo JPEG (`1152 × 1728 px`)
  in the **same folder as the recipe Markdown**:
  - `/Users/yolandatiao/1_Repos/YoloCookBlob/<Category>/<Recipe_Slug>_4x6.pdf`
  - `/Users/yolandatiao/1_Repos/YoloCookBlob/<Category>/<Recipe_Slug>_4x6.jpg`

---

## Step 6: Verify, Commit & Push

Before finishing, verify:
1. The Markdown recipe file exists in the right category directory, uses the
   recipe name (without `"Illustration"`) as the image alt text, and has valid
   relative image paths.
2. `index.md` includes the new recipe link under the right category.
3. Both the 4×6 PDF (`<Category>/<Recipe_Slug>_4x6.pdf`) and 4×6 JPEG
   (`<Category>/<Recipe_Slug>_4x6.jpg`) exist in the **same folder as the
   Markdown**. Open the card with `read_file` to visually confirm:
   - Everything fits cleanly on **1 page** with no clipped ingredients.
   - Only ingredients (no steps) appear on the card.
   - The `Yolofoodblob Ingredients Card` header, dish thumbnail, and `Scan for Full Recipe & Steps` QR code are crisp and properly aligned.
4. **Automatically commit and push** all new/updated files in
   `/Users/yolandatiao/1_Repos/YoloCookBlob` (recipe Markdown, `index.md`,
   illustration image, 4×6 PDF card, and 4×6 JPEG card) to the remote
   repository with a clear commit message (e.g., `Add <Recipe Title> recipe`).
5. Summarize the created/updated files with clickable links, report the commit
   and push status, and ask any follow-up questions about the recipe.
