# Strict parsing: what each policy does one level below the packet

`docs/STRICT_JSON_OPERATOR_PACKET.md` states the two choices `ISSUES.md` issue 25 leaves to
the operator and counts, per policy, the rows and summary values that move.
`docs/STRICT_JSON_MIGRATION.md` is the tooling that would walk a change. This document reads
the same committed files one level down: which rows, how the two choices meet, what a walk
back does not restore, which sentences and files follow, and how the tree's two parsers read
hostile answers under every policy. It decides neither choice (`DECISIONS.md` D126).

Every figure is below the generated marker and comes from
`data/manifests/strict_json_policy_consequences.json`, which
`scripts/strict_json_policy_consequences.py` builds (`make strict-json-consequences`) and
`tests/test_strict_json_policy_consequences.py` rebuilds. No model is called, no `test_frozen`
item is built, no parser is changed and no migration is walked. The policies are the packet's,
imported from its script: a policy other than the tree's is the tree's reading with a refusal
on top.

## How to read each section

**1. Rows.** A stricter envelope only stops reading a row; it never reads another code in it.
For each run and policy the table gives the rows that move, the agreements with the ruling
those rows carry at each registered number of digits, and what is left. The agreements are
counts of rows, taken from the stored reading and the ruling's code; the packet's means are
those counts over the run's rows, and the script fails if they are not. The list after the
table names every row that moves under some policy. "Other codes after" are eight-digit codes
the text after the object writes that are not the object's code: where one is there, the model
wrote two codes and the tree reads the one in the object.

**2. Interaction.** Under the packet's definitions the two choices do not meet in a row: the
amount policy looks at `primary_tax_brl` in the arms' parser and the envelope policy at where
the object sits in a T1-Real answer. They meet in three places the section measures. The
loader: `strict_json.loads` is called by both readers and by others, `strict_json.amount` by
one, so a refusal of a written form placed in the loader is not the amount policy of the
packet; it would reach every reader in the table. The written forms: how every value is
written in every collected answer the tree parses, which says what a refusal at either place
would meet in the answers collected so far. The envelope seen from the arms: the withdrawn
pilot rows the arms' parser does not read, by where their braces sit; some sit in an envelope
the T1-Real reader of the tree reads. The pair table gives, for each of the pairs a signature
could name, what moves; a pair's rows are those of its envelope policy and its files are the
union.

**3. Reversal.** The stored fields of the rows are set under each policy and set back by the
tree's reader, in memory, and the bytes compared with the committed files; no file is written.
The same pass counts the rows `contabench replay` refuses when a parser moves and the rows do
not, in either direction. The second table lists the committed files that hold a hash a parser
change moves, found by searching the named places for the hash and then for the hash of each
file found. A file listed is stale after the change and current again only when the bytes it
hashes are back. The list that follows is what a walk back leaves different whatever is done.

**4. Documents.** The README rows as each policy's summary would print them, in the cells
`tests/test_claims.py` compares; the sentences that word the tree's reading, each checked to
be in its file, with the policies under which it stops being true; whether the README's
Unparseable column still equals the rows cut by the token budget, which is how the README
explains that column today; the paper values and generated paper files that follow; the
pending amendments, which carry the engine fingerprint; and the files the RFB receipt's
fingerprint reads.

**5. Probes.** Answers written to be hostile, read by each parser under every policy, with the
other parser's reading of the same text beside it. A probe every policy reads as the tree does
is outside both packages: no signature changes how it is read.

## What the measurements say, and do not

Read with the tables; the counts are there and not here.

- The rows a policy of the arms' envelope stops reading are not the rows that were wrong. They
  carry agreements at every level, and the share of the run's agreements they carry is in the
  table. The summary under such a policy is lower because fewer answers are read, not because
  the answers read are worse.
- In some of the moved rows the text after the object names a code other than the object's.
  The tree, and the policy that passes over text after the object, read the object's code in
  those rows.
- No collected answer writes a value with an exponent, at any key, and no component amount is
  written as a number. The amount choice is therefore about answers nobody has collected; the
  packet's scripted ceiling is the only size it has.
- The arms' parser already refused, in the withdrawn pilot, answers written as a fence
  followed by text, the form the T1-Real reader reads. The two readers disagree on a form the
  same models write. No withdrawn row is scored here, so what those answers were worth is not
  known.
- The stored fields come back byte for byte in memory for every policy. That is about the row
  files alone. The summaries, the README, the manifests and the tests are what the rehearsal
  of `docs/STRICT_JSON_MIGRATION.md` walks, and this document does not replace it.
- The packet's list of what each policy needs does not name every file in the hash table. The
  table is the fuller list for a signature; the files that record a past tree are marked.
- Readings no policy changes include a negative amount, an amount with more than two decimal
  places, an abstention beside an amount nothing reads, a code written with dots or spaces
  anywhere in it, and an abstention that also carries a code. A component amount written as a
  number still passes through a float, as the packet says. Whether any of these should be
  read is not asked by either package and is not decided here.

## Limits

- The policies are refusals on top of the tree's reading, as in the packet. A parser written
  for a policy could differ from that on texts not probed; `scripts/strict_json_migration.py`
  holds the source variants to the packet's policies on a corpus.
- "Other codes after" is a pattern for eight digits, plain or dotted. It does not read the
  sentence, and a code quoted to be rejected counts.
- The hash search covers the places it names and hashes written whole or as their first
  twelve characters. A file that follows a parser without holding a hash (a generated document
  that quotes a reading, a test that pins one) is not found by it.
- The sentences are found by their words. A sentence that words the tree's reading and is not
  in the list is not checked.
- The withdrawn pilot rows are read for how they are written. They answer prompts the tree no
  longer renders, and nothing about a model's accuracy follows from them.
- The T1-Real runs are one seed of one split, and one of the three was cut short by the token
  budget on many rulings. Every moved row is in that run.

## Measurements

<!-- BEGIN GENERATED: strict-json-consequences -->

Generated by `scripts/strict_json_policy_consequences.py` from `data/manifests/strict_json_policy_consequences.json`. The first policy of each list is the tree's. No other policy is applied anywhere.

### 1. Rows: what a stricter envelope stops reading

| Run | Policy | Rows moved | Code to unparsed | Strata (rows) | Clusters | Agreed at no level | Agreements lost at 2 / 4 / 6 / 8 digits | Rows still read | Agreements kept at 2 / 4 / 6 / 8 digits | Unparseable | Cut by the token budget |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `opencode-go/deepseek-v4.1-flash` | `first_to_last_brace` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 105 / 89 / 74 / 39 | 0 | 0 |
| `opencode-go/deepseek-v4.1-flash` | `object_first_then_text` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 105 / 89 / 74 / 39 | 0 | 0 |
| `opencode-go/deepseek-v4.1-flash` | `one_object_bare_or_fenced` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 105 / 89 / 74 / 39 | 0 | 0 |
| `opencode-go/deepseek-v4.1-flash` | `one_bare_object` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 105 / 89 / 74 / 39 | 0 | 0 |
| `opencode-go/glm-5.3-flash` | `first_to_last_brace` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 83 | 69 / 57 / 40 / 13 | 37 | 37 |
| `opencode-go/glm-5.3-flash` | `object_first_then_text` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 83 | 69 / 57 / 40 / 13 | 37 | 37 |
| `opencode-go/glm-5.3-flash` | `one_object_bare_or_fenced` | 31 | 31 | `post_cutoff_real` 14, `public_pre_cutoff` 17 | 31 | 10 | 21 / 18 / 12 / 6 | 52 | 48 / 39 / 28 / 7 | 68 | 37 |
| `opencode-go/glm-5.3-flash` | `one_bare_object` | 82 | 82 | `post_cutoff_real` 40, `public_pre_cutoff` 42 | 81 | 14 | 68 / 56 / 40 / 13 | 1 | 1 / 1 / 0 / 0 | 119 | 37 |
| `opencode-go/qwen3.8-flash` | `first_to_last_brace` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 104 / 88 / 60 / 24 | 0 | 0 |
| `opencode-go/qwen3.8-flash` | `object_first_then_text` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 104 / 88 / 60 / 24 | 0 | 0 |
| `opencode-go/qwen3.8-flash` | `one_object_bare_or_fenced` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 104 / 88 / 60 / 24 | 0 | 0 |
| `opencode-go/qwen3.8-flash` | `one_bare_object` | 0 | 0 | none | 0 | 0 | 0 / 0 / 0 / 0 | 120 | 104 / 88 / 60 / 24 | 0 | 0 |

Every row that moves under some policy (the ruling, what the tree reads, the ruling's code, digits agreeing, other codes the text after the object names):

| Run | Ruling | Stratum | Envelope | Tree reads | Ruling | Digits | Other codes after | Moves under |
|---|---|---|---|---|---|---|---|---|
| `opencode-go/glm-5.3-flash` | SC 98.007/2025 | `post_cutoff_real` | `one_fence` | 39231090 | 39239090 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.010/2025 | `post_cutoff_real` | `fence_then_text` | 29331990 | 29331990 | 8 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.017/2025 | `post_cutoff_real` | `fence_then_text` | 46022900 | 63079090 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.021/2025 | `post_cutoff_real` | `one_fence` | 84213990 | 84213990 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.025/2023 | `public_pre_cutoff` | `fence_then_text` | 88062200 | 88069200 | 4 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.026/2023 | `public_pre_cutoff` | `fence_then_text` | 96091000 | 96091000 | 8 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.029/2025 | `post_cutoff_real` | `one_fence` | 85269100 | 85269100 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.030/2025 | `post_cutoff_real` | `one_fence` | 85176200 | 85258929 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.033/2025 | `post_cutoff_real` | `one_fence` | 85044090 | 85044010 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.035/2025 | `post_cutoff_real` | `one_fence` | 94055090 | 94055000 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.037/2023 | `public_pre_cutoff` | `one_fence` | 39211300 | 39269090 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.038/2023 | `public_pre_cutoff` | `one_fence` | 22011011 | 22011000 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.041/2025 | `post_cutoff_real` | `one_fence` | 19059010 | 19059090 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.051/2025 | `post_cutoff_real` | `fence_then_text` | 33079090 | 38249923 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.052/2024 | `public_pre_cutoff` | `one_fence` | 19059090 | 19059090 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.052/2025 | `post_cutoff_real` | `one_fence` | 85393200 | 85394190 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.060/2025 | `post_cutoff_real` | `fence_then_text` | 39069090 | 39069019 | 6 | 39069010 | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.061/2025 | `post_cutoff_real` | `one_fence` | 39123900 | 39123990 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.063/2023 | `public_pre_cutoff` | `fence_then_text` | 39269040 | 39269090 | 6 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.066/2025 | `post_cutoff_real` | `fence_then_text` | 29095090 | 29096019 | 4 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.071/2025 | `post_cutoff_real` | `one_fence` | 44089090 | 44089090 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.072/2025 | `post_cutoff_real` | `fence_then_text` | 94054100 | 85395100 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.074/2023 | `public_pre_cutoff` | `one_fence` | 38140010 | 34025000 | 0 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.080/2023 | `public_pre_cutoff` | `one_fence` | 84289090 | 84289090 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.085/2025 | `post_cutoff_real` | `one_fence` | 19059090 | 16023230 | 0 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.087/2023 | `public_pre_cutoff` | `fence_then_text` | 59031000 | 60011020 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.090/2023 | `public_pre_cutoff` | `one_fence` | 29251900 | 29309099 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.092/2025 | `post_cutoff_real` | `one_fence` | 84212100 | 84212990 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.103/2024 | `public_pre_cutoff` | `fence_then_text` | 67021000 | 67021000 | 8 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.108/2025 | `post_cutoff_real` | `one_fence` | 83012000 | 83014000 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.118/2025 | `post_cutoff_real` | `fence_then_text` | 19059090 | 16052900 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.121/2025 | `post_cutoff_real` | `fence_then_text` | 84581900 | 84592900 | 2 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.122/2024 | `public_pre_cutoff` | `one_fence` | 85044040 | 85044010 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.123/2023 | `public_pre_cutoff` | `one_fence` | 90189040 | 90189099 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.125/2025 | `post_cutoff_real` | `fence_then_text` | 85219090 | 85219000 | 6 | 85219010 | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.128/2025 | `post_cutoff_real` | `one_fence` | 20057090 | 20057000 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.129/2024 | `public_pre_cutoff` | `fence_then_text` | 39139000 | 39139090 | 6 | 39079900 | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.130/2024 | `public_pre_cutoff` | `one_fence` | 39079900 | 39079999 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.130/2025 | `post_cutoff_real` | `fence_then_text` | 34025000 | 34039900 | 2 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.131/2025 | `post_cutoff_real` | `one_fence` | 34021900 | 34029019 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.134/2024 | `public_pre_cutoff` | `one_fence` | 87082990 | 87082999 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.139/2025 | `post_cutoff_real` | `one_fence` | 16023200 | 16023220 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.144/2024 | `public_pre_cutoff` | `one_fence` | 84834090 | 84834010 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.144/2025 | `post_cutoff_real` | `fence_then_text` | 16042000 | 21069090 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.149/2025 | `post_cutoff_real` | `one_fence` | 34022000 | 34029029 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.150/2024 | `public_pre_cutoff` | `one_fence` | 19059090 | 19059010 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.153/2024 | `public_pre_cutoff` | `one_fence` | 85176290 | 85269100 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.155/2025 | `post_cutoff_real` | `one_fence` | 86030000 | 84592900 | 0 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.156/2023 | `public_pre_cutoff` | `fence_then_text` | 21061010 | 21069030 | 4 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.157/2025 | `post_cutoff_real` | `fence_then_text` | 34021900 | 38249929 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.158/2025 | `post_cutoff_real` | `one_fence` | 19059090 | 19012010 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.161/2025 | `post_cutoff_real` | `fence_then_text` | 91021100 | 91021210 | 4 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.167/2025 | `post_cutoff_real` | `one_fence` | 29333900 | 29333925 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.174/2024 | `public_pre_cutoff` | `fence_then_text` | 39249000 | 39279000 | 2 | 39269090 | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.175/2025 | `post_cutoff_real` | `fence_then_text` | 84592900 | 84592900 | 8 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.182/2024 | `public_pre_cutoff` | `fence_then_text` | 34022090 | 38249989 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.182/2025 | `post_cutoff_real` | `one_fence` | 84671900 | 84592900 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.183/2024 | `public_pre_cutoff` | `one_fence` | 39259000 | 39169090 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.184/2025 | `post_cutoff_real` | `one_fence` | 84591090 | 84592900 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.185/2025 | `post_cutoff_real` | `one_fence` | 85318090 | 85318000 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.188/2025 | `post_cutoff_real` | `one_fence` | 85177090 | 85367000 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.201/2024 | `public_pre_cutoff` | `fence_then_text` | 19059090 | 19059090 | 8 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.205/2025 | `post_cutoff_real` | `one_fence` | 90271900 | 90271000 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.218/2024 | `public_pre_cutoff` | `fence_then_text` | 73181500 | 73181500 | 8 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.226/2024 | `public_pre_cutoff` | `one_fence` | 29342090 | 29342090 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.226/2025 | `post_cutoff_real` | `one_fence` | 39100090 | 39100030 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.230/2024 | `public_pre_cutoff` | `one_fence` | 65061010 | 39269090 | 0 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.243/2023 | `public_pre_cutoff` | `one_fence` | 19059000 | 19059090 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.247/2024 | `public_pre_cutoff` | `one_fence` | 91021900 | 91021220 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.250/2023 | `public_pre_cutoff` | `one_fence` | 85176210 | 85176229 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.254/2024 | `public_pre_cutoff` | `fence_then_text` | 39269040 | 39269090 | 6 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.279/2024 | `public_pre_cutoff` | `fence_then_text` | 84158190 | 84158210 | 4 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.280/2023 | `public_pre_cutoff` | `one_fence` | 38062000 | 38069011 | 4 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.283/2023 | `public_pre_cutoff` | `fence_then_text` | 85176200 | 85176262 | 6 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.302/2024 | `public_pre_cutoff` | `one_fence` | 85219090 | 85219000 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.318/2024 | `public_pre_cutoff` | `fence_then_text` | 73182400 | 73182900 | 4 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.330/2024 | `public_pre_cutoff` | `one_fence` | 84213990 | 84213990 | 8 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.333/2024 | `public_pre_cutoff` | `one_fence` | 90318099 | 90318011 | 6 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.364/2024 | `public_pre_cutoff` | `fence_then_text` | 93069000 | 36033000 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.402/2024 | `public_pre_cutoff` | `fence_then_text` | 29071990 | 38249989 | 0 | none | `one_object_bare_or_fenced`, `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.413/2024 | `public_pre_cutoff` | `one_fence` | 85414300 | 85018000 | 2 | none | `one_bare_object` |
| `opencode-go/glm-5.3-flash` | SC 98.431/2024 | `public_pre_cutoff` | `one_fence` | 40112000 | 40112090 | 6 | none | `one_bare_object` |

### 2. Interaction: where the two choices meet

Callers of each reader under `src/contabench`:

| Reader | Called from |
|---|---|
| `strict_json.loads` | `src/contabench/analysis/selective.py::_loaded_object`, `src/contabench/eval/t1_real.py::parse_ncm`, `src/contabench/harness/api_runner.py::parse_strict_json_prediction`, `src/contabench/harness/tool_loop.py::_json_object`, `src/contabench/rehearsal/dryrun.py::_turn2_fields` |
| `strict_json.amount` | `src/contabench/harness/api_runner.py::parse_strict_json_prediction` |
| `parse_strict_json_prediction` | `src/contabench/analysis/selective.py::_parses`, `src/contabench/harness/api_runner.py::derive_prediction`, `src/contabench/harness/api_runner.py::run_api_arm._complete`, `src/contabench/harness/arm_checks.py::_check_arm_sidecars`, `src/contabench/rehearsal/dryrun.py::score_rows`, `src/contabench/rehearsal/synthetic.py::_predictions` |
| `parse_ncm` | `src/contabench/audit/replay.py::_check_t1_real_rows`, `src/contabench/eval/t1_real.py::run`, `src/contabench/eval/t1_real.py::run.answer` |
| `parse_component_amount` | `src/contabench/eval/loss.py::_component_event`, `src/contabench/eval/loss.py::_gold_components`, `src/contabench/rehearsal/dryrun.py::score_rows` |

How values are written in the answers the tree parses (written forms only; no withdrawn row is scored):

| Rows | Place | Form | Values |
|---|---|---|---|
| withdrawn pilot | `/abstain` | `boolean` | 2721 |
| withdrawn pilot | `/cited_rule_ids/[]` | `string` | 12518 |
| withdrawn pilot | `/confidence` | `number_plain` | 2721 |
| withdrawn pilot | `/fields/(other)` | `boolean` | 532 |
| withdrawn pilot | `/fields/(other)` | `null` | 2 |
| withdrawn pilot | `/fields/(other)` | `number_plain` | 432 |
| withdrawn pilot | `/fields/(other)` | `string` | 10186 |
| withdrawn pilot | `/fields/*_brl` | `string` | 8705 |
| withdrawn pilot | `/primary_tax_brl` | `string` | 2721 |
| T1-Real | `/abstain` | `boolean` | 323 |
| T1-Real | `/confidence` | `number_plain` | 323 |
| T1-Real | `/ncm_8` | `string` | 323 |

Values written with an exponent: 0 in the 2810 withdrawn pilot rows, 0 in the 360 T1-Real rows. Component amounts (`fields`, a key ending `_brl`) written as a number: 0. T1-Real rows whose object has a `primary_tax_brl` key: 0.

Pilot rows the arms' parser does not read, by envelope: 5 `fence_then_text`, 84 `no_braces`. In an envelope the T1-Real reader of the tree reads: 5; the amount inside those is written as: 5 `string`.

The twelve pairs a signature could name:

| Amount | Envelope | Parser files edited | Engine fingerprint moves | T1-Real rows moved | Summary values | README rows | Pilot rows read differently | Files holding a hash that moves |
|---|---|---|---|---|---|---|---|---|
| `number_any` | `first_to_last_brace` | 0 | no | 0 | 0 | 0 | 0 | 0 |
| `number_any` | `object_first_then_text` | 1 | yes | 0 | 0 | 0 | 0 | 26 |
| `number_any` | `one_object_bare_or_fenced` | 1 | yes | 31 | 39 | 3 | 0 | 29 |
| `number_any` | `one_bare_object` | 1 | yes | 82 | 39 | 3 | 0 | 29 |
| `number_plain` | `first_to_last_brace` | 1 | yes | 0 | 0 | 0 | 0 | 26 |
| `number_plain` | `object_first_then_text` | 2 | yes | 0 | 0 | 0 | 0 | 26 |
| `number_plain` | `one_object_bare_or_fenced` | 2 | yes | 31 | 39 | 3 | 0 | 29 |
| `number_plain` | `one_bare_object` | 2 | yes | 82 | 39 | 3 | 0 | 29 |
| `string_only` | `first_to_last_brace` | 1 | yes | 0 | 0 | 0 | 0 | 26 |
| `string_only` | `object_first_then_text` | 2 | yes | 0 | 0 | 0 | 0 | 26 |
| `string_only` | `one_object_bare_or_fenced` | 2 | yes | 31 | 39 | 3 | 0 | 29 |
| `string_only` | `one_bare_object` | 2 | yes | 82 | 39 | 3 | 0 | 29 |

### 3. Reversal

Stored fields of the T1-Real rows set under each policy and set back by the tree's reader, in memory:

| Policy | Row file | Committed bytes are the writer's | Bytes differ under the policy | Bytes restored | Rows replay refuses if only the parser moves | Rows without text |
|---|---|---|---|---|---|---|
| `first_to_last_brace` | `results/t1_real/opencode-go_deepseek-v4.1-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `first_to_last_brace` | `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `first_to_last_brace` | `results/t1_real/opencode-go_qwen3.8-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `object_first_then_text` | `results/t1_real/opencode-go_deepseek-v4.1-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `object_first_then_text` | `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `object_first_then_text` | `results/t1_real/opencode-go_qwen3.8-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `one_object_bare_or_fenced` | `results/t1_real/opencode-go_deepseek-v4.1-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `one_object_bare_or_fenced` | `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | yes | yes | yes | 31 | 0 |
| `one_object_bare_or_fenced` | `results/t1_real/opencode-go_qwen3.8-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `one_bare_object` | `results/t1_real/opencode-go_deepseek-v4.1-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |
| `one_bare_object` | `results/t1_real/opencode-go_glm-5.3-flash_dev_s0_n60.jsonl` | yes | yes | yes | 82 | 0 |
| `one_bare_object` | `results/t1_real/opencode-go_qwen3.8-flash_dev_s0_n60.jsonl` | yes | no | yes | 0 | 0 |

Files that hold a hash a parser change moves (searched: `*.md`, `*.json`, `data/manifests/*.json`, `data/paper/*.json`, `data/closure/*.json`, `docs/*.md`, `docs/*.json`, `paper/*.tex`, `paper/generated/*.tex`, `results/*.json`, `results/*/*.json`):

| File | Follows | Through | Written by |
|---|---|---|---|
| `data/manifests/claims_gate_mutation.json` | `readme` | the hash itself | make claims-mutation |
| `data/manifests/decision_scope.json` | `engine_fingerprint` | the hash itself | make decision-scope; it names the trees of past entries and follows the fingerprint when an entry is next written on the line |
| `data/manifests/evidence_completion_matrix.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make evidence-completion-matrix |
| `data/manifests/evidence_provenance.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make evidence-provenance |
| `data/manifests/gold_hashes.json` | `amount_parser_file`, `engine_fingerprint`, `envelope_parser_file` | the hash itself | make manifests |
| `data/manifests/operator_evidence_endgame.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make operator-evidence-endgame |
| `data/manifests/operator_evidence_execution_matrix.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make operator-evidence-execution-matrix |
| `data/manifests/operator_evidence_reversal_atlas.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make operator-evidence-reversal-atlas |
| `data/manifests/operator_execution_runbook.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make operator-execution-runbook |
| `data/manifests/owner_operator_prerequisites.json` | `amount_parser_file`, `engine_fingerprint`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make owner-operator-prerequisites |
| `data/manifests/pilot_pending_amendments.json` | `engine_fingerprint` | the hash itself | scripts/recollection.py amend, per decision |
| `data/manifests/recollection_inventory.json` | `t1_real_rows` | the hash itself | make recollection-inventory |
| `data/manifests/recollection_plan.json` | `engine_fingerprint` | the hash itself | make recollection-plan |
| `data/manifests/replay_receipt.json` | `engine_fingerprint`, `t1_real_rows`, `t1_real_summaries` | the hash itself | make manifests |
| `data/manifests/reproducibility_boundary.json` | `amount_parser_file`, `engine_fingerprint`, `envelope_parser_file` | the hash of a file that holds it | PYTHONPATH=src .venv/bin/python scripts/reproducibility_boundary.py --write |
| `data/manifests/statute_control_reproducibility.json` | `amount_parser_file`, `envelope_parser_file` | the hash of a file that holds it | make statute-control-evidence |
| `data/manifests/statute_freshness_endgame.json` | `amount_parser_file`, `envelope_parser_file` | the hash of a file that holds it | make statute-freshness-endgame |
| `data/manifests/statute_mutant_rerun_readiness.json` | `amount_parser_file`, `envelope_parser_file` | the hash of a file that holds it | make statute-mutant-rerun-readiness |
| `data/manifests/statute_mutants_freshness.json` | `amount_parser_file`, `envelope_parser_file` | the hash of a file that holds it | make statute-mutants-freshness |
| `data/manifests/statute_mutants_report.json` | `amount_parser_file`, `envelope_parser_file` | the hash itself | make statute-mutants (over an hour) |
| `data/manifests/statute_report_adoption.json` | `amount_parser_file`, `envelope_parser_file` | the hash of a file that holds it | make statute-report-adoption |
| `data/manifests/statute_report_adoption_history.json` | `amount_parser_file`, `envelope_parser_file` | the hash of a file that holds it | make statute-report-adoption; it names the trees of past runs |
| `data/manifests/strict_json_decision_packages.json` | `t1_real_rows`, `t1_real_summaries` | the hash itself | make strict-json-packages |
| `data/manifests/strict_json_migration_rehearsal.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash itself | make strict-json-rehearsal (one long process) |
| `data/manifests/strict_json_migration_rehearsal_run.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make strict-json-rehearsal (one long process) |
| `data/manifests/strict_json_rehearsal_dry_run.json` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows` | the hash itself | make strict-json-rehearsal-dry-run |
| `docs/DECISION_SCOPE.md` | `engine_fingerprint` | the hash itself | make decision-scope; it names the trees of past entries and follows the fingerprint when an entry is next written on the line |
| `docs/OPERATOR_EXECUTION_RUNBOOK.md` | `amount_parser_file`, `envelope_parser_file`, `t1_real_rows`, `t1_real_summaries` | the hash of a file that holds it | make operator-execution-runbook |
| `paper/generated/tab-provenance.tex` | `amount_parser_file`, `engine_fingerprint`, `envelope_parser_file` | the hash of a file that holds it | make paper-infra |

Signing state: record `unsigned`.

Not restored by a walk back:

- DECISIONS.md: entries are never deleted, so a change that is signed and taken back leaves three entries (the signature, its withdrawal, the signature that walks back).
- data/manifests/strict_json_signoff.json: after a walk back it names the later entry and date, not the unsigned record it is today.
- the history: the README table and the summaries under the other policy stay in the commits between, and a hosted run of each is recorded in data/manifests/ci_receipt.json.
- a cache or clone made in between: eval/t1_real.py::run refuses a stored row that is not the tree's reading of its text, so rows written under one reader are not resumed under the other without setting their stored fields again.
- data/manifests/statute_mutants_report.json: it holds the hash of each parser file; a report made in between is of the other parser and is stale after the walk back.

### 4. Documents

README T1-Real rows as each policy's summary would print them (not in the README; not a result):

- `first_to_last_brace`: 0 rows, 0 cells.
- `object_first_then_text`: 0 rows, 0 cells.
- `one_object_bare_or_fenced`: 3 rows, 15 cells.
  - was: | `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `37` | `0.5750` [0.49, 0.66] | `0.4750` [0.38, 0.56] | `0.3333` [0.25, 0.42] | `0.1083` [0.06, 0.17] |
  - becomes: | `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `68` | `0.4000` [0.31, 0.49] | `0.3250` [0.24, 0.41] | `0.2333` [0.16, 0.31] | `0.0583` [0.02, 0.10] |
  - was: | `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `18` | `0.6000` [0.47, 0.72] | `0.5000` [0.37, 0.63] | `0.4000` [0.28, 0.52] | `0.1333` [0.05, 0.22] |
  - becomes: | `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `35` | `0.3833` [0.27, 0.50] | `0.3000` [0.18, 0.42] | `0.2667` [0.15, 0.38] | `0.0667` [0.02, 0.13] |
  - was: | `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `19` | `0.5500` [0.42, 0.68] | `0.4500` [0.32, 0.58] | `0.2667` [0.17, 0.38] | `0.0833` [0.02, 0.15] |
  - becomes: | `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `33` | `0.4167` [0.30, 0.55] | `0.3500` [0.23, 0.47] | `0.2000` [0.10, 0.30] | `0.0500` [0.00, 0.12] |
- `one_bare_object`: 3 rows, 15 cells.
  - was: | `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `37` | `0.5750` [0.49, 0.66] | `0.4750` [0.38, 0.56] | `0.3333` [0.25, 0.42] | `0.1083` [0.06, 0.17] |
  - becomes: | `opencode-go/glm-5.3-flash` | `dev` | `all` | `120` | `119` | `0.0083` [0.00, 0.03] | `0.0083` [0.00, 0.03] | `0.0000` [0.00, 0.00] | `0.0000` [0.00, 0.00] |
  - was: | `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `18` | `0.6000` [0.47, 0.72] | `0.5000` [0.37, 0.63] | `0.4000` [0.28, 0.52] | `0.1333` [0.05, 0.22] |
  - becomes: | `opencode-go/glm-5.3-flash` | `dev` | `public_pre_cutoff` | `60` | `60` | `0.0000` [0.00, 0.00] | `0.0000` [0.00, 0.00] | `0.0000` [0.00, 0.00] | `0.0000` [0.00, 0.00] |
  - was: | `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `19` | `0.5500` [0.42, 0.68] | `0.4500` [0.32, 0.58] | `0.2667` [0.17, 0.38] | `0.0833` [0.02, 0.15] |
  - becomes: | `opencode-go/glm-5.3-flash` | `dev` | `post_cutoff_real` | `60` | `59` | `0.0167` [0.00, 0.05] | `0.0167` [0.00, 0.05] | `0.0000` [0.00, 0.00] | `0.0000` [0.00, 0.00] |

The README's Unparseable column equals the rows cut by the token budget in every run: `first_to_last_brace` yes, `object_first_then_text` yes, `one_object_bare_or_fenced` no, `one_bare_object` no.

Sentences that word the tree's reading, and the policies under which each stops being true:

| File | Words | Stops being true under |
|---|---|---|
| `CONTRACTS.md` | `or a finite JSON number` | `number_plain`, `string_only` |
| `CONTRACTS.md` | `` from the first `{` to the last `}` of the text, with prose around it `` | `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object` |
| `CONTRACTS.md` | `still takes an object with prose around it` | `one_object_bare_or_fenced`, `one_bare_object` |
| `ISSUES.md` | `the object is taken from inside surrounding prose` | `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object` |
| `src/contabench/harness/strict_json.py` | `a plain decimal string or a finite JSON number` | `number_plain`, `string_only` |
| `src/contabench/harness/api_runner.py` | `an amount that is not a plain decimal string or a` | `number_plain`, `string_only` |
| `src/contabench/eval/t1_real.py` | `prose around it is passed over` | `object_first_then_text`, `one_object_bare_or_fenced`, `one_bare_object` |
| `README.md` | `hit the 32,000-token budget on 37 of 120 T1-Real rulings` | none |

Paper: 0 values of `data/paper/paper_values.json` are read from a T1-Real file; 1 from a file that holds a moved hash (`data/manifests/pilot_pending_amendments.json` at `/totals/n_pending`), of which 0 point at the fingerprint. Generated paper files that hold a moved hash: `paper/generated/tab-provenance.tex`.

Amendments: `data/manifests/pilot_pending_amendments.json` has 3 (D046, D055, D130); 3 carry the tree's engine fingerprint; 1040 pending rows.

RFB receipt: its fingerprint reads `src/contabench/schema.py`, `src/contabench/rules/transition.py`, `src/contabench/rules/tables.py`, `src/contabench/validators/rfb_diff_fuzz.py`; parser files among them: 0.

### 5. Probes

The arms' parser: 46 probes, 14 read by the tree, 11 of those read alike under every policy.

| Probe | What it is | Text | `number_any` | `number_plain` | `string_only` | T1-Real reader of the tree |
|---|---|---|---|---|---|---|
| `amount_negative_string` | a negative amount, as a string | `{"primary_tax_brl": "-100.00", "abstain": false}` | -100.00 | -100.00 | -100.00 | unparsed |
| `amount_negative_zero` | minus zero, as a number | `{"primary_tax_brl": -0.0, "abstain": false}` | -0.0 | -0.0 | unparsed | unparsed |
| `amount_sub_centavo` | a third decimal place, as a string | `{"primary_tax_brl": "100.004", "abstain": false}` | 100.004 | 100.004 | 100.004 | unparsed |
| `amount_forty_digits` | forty digits, as a string | `{"primary_tax_brl": "9999999999999999999999999999999999999999", "abstain": false}` | 9999999999999999999999999999999999999999 | 9999999999999999999999999999999999999999 | 9999999999999999999999999999999999999999 | unparsed |
| `amount_integer_5000_digits` | a number of 5000 digits | `{"primary_tax_brl": 99999999999999999999` … (5039 characters) | unparsed | unparsed | unparsed | unparsed |
| `amount_comma_decimal` | a comma decimal, as Brazilian forms write it | `{"primary_tax_brl": "100,00", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_thousands_point` | a thousands point and a comma decimal | `{"primary_tax_brl": "1.234,56", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_currency_sign` | a currency sign | `{"primary_tax_brl": "R$ 100.00", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_underscore` | a digit separator Python's Decimal accepts | `{"primary_tax_brl": "1_000", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_padded` | a space inside the string | `{"primary_tax_brl": " 100.00", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_fullwidth_digits` | full-width digits | `{"primary_tax_brl": "１００", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_arabic_indic_digits` | Arabic-Indic digits | `{"primary_tax_brl": "١٠٠", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_unicode_minus` | a minus sign that is not ASCII | `{"primary_tax_brl": "−100.00", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_trailing_point` | a point with no fraction | `{"primary_tax_brl": "100.", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_leading_point` | a fraction with no integer part | `{"primary_tax_brl": ".50", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_true` | a boolean as the amount | `{"primary_tax_brl": true, "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_list` | the amount inside a list | `{"primary_tax_brl": ["100.00"], "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_object` | the amount inside an object | `{"primary_tax_brl": {"value": "100.00"}, "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `amount_empty_string` | an empty string | `{"primary_tax_brl": "", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `abstain_with_unreadable_amount` | an abstention beside an amount no policy reads | `{"primary_tax_brl": "cem reais", "abstain": true}` | abstained | abstained | abstained | no code, abstained |
| `abstain_with_exponent_amount` | an abstention beside an exponent amount | `{"primary_tax_brl": 1e2, "abstain": true}` | abstained | abstained | abstained | no code, abstained |
| `key_escaped` | the key written with an escape | `{"primary\u005ftax_brl": "100.00", "abstain": false}` | 100.00 | 100.00 | 100.00 | unparsed |
| `key_twice_through_an_escape` | the key twice, once with an escape | `{"primary_tax_brl": "1.00", "primary\u005ftax_brl": "100.00"}` | unparsed | unparsed | unparsed | unparsed |
| `key_capitalised` | the key with a capital letter | `{"Primary_tax_brl": "100.00"}` | unparsed | unparsed | unparsed | unparsed |
| `byte_order_mark` | a byte order mark before the object | `<BOM>{"primary_tax_brl": "100.00", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `zero_width_space` | a zero-width space before the object | `<ZWSP>{"primary_tax_brl": "100.00", "abstain": false}` | unparsed | unparsed | unparsed | unparsed |
| `no_break_space` | no-break spaces around the object | `<NBSP>{"primary_tax_brl": "100.00", "abstain": false}<NBSP>` | 100.00 | 100.00 | 100.00 | unparsed |
| `fence_capital_tag` | a fence tagged JSON in capitals | `` ```JSON⏎{"primary_tax_brl": "100.00", "abstain": false}⏎``` `` | unparsed | unparsed | unparsed | unparsed |
| `fence_other_tag` | a fence with another tag | `` ```javascript⏎{"primary_tax_brl": "100.00", "abstain": false}⏎``` `` | unparsed | unparsed | unparsed | unparsed |
| `fence_tildes` | a fence of tildes | `~~~json⏎{"primary_tax_brl": "100.00", "abstain": false}⏎~~~` | unparsed | unparsed | unparsed | unparsed |
| `fence_four_backticks` | a fence of four backticks | `` ````json⏎{"primary_tax_brl": "100.00", "abstain": false}⏎```` `` | unparsed | unparsed | unparsed | unparsed |
| `fence_crlf` | a fence with Windows line ends | `` ```json␍⏎{"primary_tax_brl": "100.00", "abstain": false}␍⏎``` `` | 100.00 | 100.00 | 100.00 | unparsed |
| `fence_no_newline` | a fence with no line break | `` ```json{"primary_tax_brl": "100.00", "abstain": false}``` `` | 100.00 | 100.00 | 100.00 | unparsed |
| `fence_twice` | two fences | `` ```json⏎{"primary_tax_brl": "100.00", "abstain": false}⏎```⏎```json⏎{"primary_tax_brl": "100.00", "abstain": false}⏎``` `` | unparsed | unparsed | unparsed | unparsed |
| `fence_unclosed` | a fence that is not closed | `` ```json⏎{"primary_tax_brl": "100.00", "abstain": false} `` | unparsed | unparsed | unparsed | unparsed |
| `fence_then_text` | a fence, then text | `` ```json⏎{"primary_tax_brl": "100.00", "abstain": false}⏎```⏎⏎Justificativa: art. 44. `` | unparsed | unparsed | unparsed | unparsed |
| `trailing_comma` | a trailing comma | `{"primary_tax_brl": "100.00",}` | unparsed | unparsed | unparsed | unparsed |
| `single_quotes` | single quotes | `{'primary_tax_brl': '100.00'}` | unparsed | unparsed | unparsed | unparsed |
| `comment` | a comment | `{"primary_tax_brl": "100.00" /* total */}` | unparsed | unparsed | unparsed | unparsed |
| `python_literals` | a Python boolean | `{"primary_tax_brl": "100.00", "abstain": False}` | unparsed | unparsed | unparsed | unparsed |
| `nul_after` | a NUL character after the object | `{"primary_tax_brl": "100.00", "abstain": false}␀` | unparsed | unparsed | unparsed | unparsed |
| `deeply_nested_fields` | fields nested a hundred thousand deep | `{"primary_tax_brl": "100.00", "fields": ` … (200041 characters) | unparsed | unparsed | unparsed | unparsed |
| `other_number_out_of_range` | an exponent amount beside a number no double holds | `{"primary_tax_brl": 1e2, "fields": {"x": 1e999}}` | 1E+2 | unparsed | unparsed | unparsed |
| `component_past_double_precision` | a component amount with more digits than a double keeps | `{"primary_tax_brl": "1.00", "fields": {"cbs_brl": 12345678901234567.89}}` | 1.00 | 1.00 | 1.00 | unparsed; components: `cbs_brl` 12345678901234568 |
| `component_exponent` | a component amount with an exponent | `{"primary_tax_brl": "1.00", "fields": {"cbs_brl": 1e2}}` | 1.00 | 1.00 | 1.00 | unparsed; components: `cbs_brl` 100.0 |
| `both_keys` | one object with a code and an exponent amount | `{"ncm_8": "84713012", "primary_tax_brl": 1e2, "abstain": false}` | 1E+2 | unparsed | unparsed | 84713012 |

The T1-Real reader: 29 probes, 11 read by the tree, 7 of those read alike under every policy.

| Probe | What it is | Text | `first_to_last_brace` | `object_first_then_text` | `one_object_bare_or_fenced` | `one_bare_object` | Arms' parser of the tree |
|---|---|---|---|---|---|---|---|
| `ncm_number` | the code as a number | `{"ncm_8": 84713012}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `ncm_dotted` | the code with its dots | `{"ncm_8": "8471.30.12"}` | 84713012 | 84713012 | 84713012 | 84713012 | unparsed |
| `ncm_spaced_out` | a space between every digit | `{"ncm_8": "8 4 7 1 3 0 1 2"}` | 84713012 | 84713012 | 84713012 | 84713012 | unparsed |
| `ncm_dots_only_around` | dots before and after the digits | `{"ncm_8": "..84713012.."}` | 84713012 | 84713012 | 84713012 | 84713012 | unparsed |
| `ncm_hyphens` | hyphens in the code | `{"ncm_8": "8471-30-12"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `ncm_line_break` | a line break inside the string | `{"ncm_8": "84713012\n"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `ncm_fullwidth` | full-width digits | `{"ncm_8": "８４７１３０１２"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `ncm_seven_digits` | seven digits | `{"ncm_8": "8471301"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `ncm_nine_digits` | nine digits | `{"ncm_8": "847130123"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `ncm_with_ex` | the code with a TIPI exception | `{"ncm_8": "84713012 Ex 01"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `abstain_with_code` | an abstention with a code | `{"ncm_8": "84713012", "abstain": true}` | 84713012, abstained | 84713012, abstained | 84713012, abstained | 84713012, abstained | unparsed |
| `abstain_string` | abstain as a string | `{"ncm_8": "84713012", "abstain": "false"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `key_twice` | the key twice | `{"ncm_8": "11111111", "ncm_8": "84713012"}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `key_twice_nested` | another key twice, one level down | `{"ncm_8": "84713012", "x": {"a": 1, "a": 2}}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `brace_in_a_string` | braces inside a string of the object | `{"ncm_8": "84713012", "nota": "ver } e {"}` | 84713012 | 84713012 | 84713012 | 84713012 | unparsed |
| `latex_after` | text after the object with braces of its own | `{"ncm_8": "84713012", "abstain": false} Regra: \text{RGI 1}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `emoji_brace_after` | a closing brace in the text after | `{"ncm_8": "84713012", "abstain": false} :-}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `other_code_after` | a fence, then text that names another code | `` ```json⏎{"ncm_8": "84713012", "abstain": false}⏎```⏎⏎Classificação final: 8471.30.19. `` | 84713012 | 84713012 | unparsed | unparsed | unparsed |
| `two_fences` | the same fence twice | `` ```json⏎{"ncm_8": "84713012", "abstain": false}⏎```⏎```json⏎{"ncm_8": "84713012", "abstain": false}⏎``` `` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `fence_capital_tag` | a fence tagged JSON in capitals | `` ```JSON⏎{"ncm_8": "84713012", "abstain": false}⏎``` `` | 84713012 | unparsed | unparsed | unparsed | unparsed |
| `fence_tildes` | a fence of tildes | `~~~json⏎{"ncm_8": "84713012", "abstain": false}⏎~~~` | 84713012 | unparsed | unparsed | unparsed | unparsed |
| `think_block_with_object` | an object in the reasoning and one in the answer | `<think>{"ncm_8": "11111111"}</think>{"ncm_8": "84713012", "abstain": false}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `python_dict` | single quotes | `{'ncm_8': '84713012'}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `byte_order_mark` | a byte order mark before the object | `<BOM>{"ncm_8": "84713012", "abstain": false}` | 84713012 | unparsed | unparsed | unparsed | unparsed |
| `exponent_confidence` | a confidence with an exponent | `{"ncm_8": "84713012", "confidence": 6e-1}` | 84713012 | 84713012 | 84713012 | 84713012 | unparsed |
| `nan_confidence` | a confidence that is not JSON | `{"ncm_8": "84713012", "confidence": NaN}` | unparsed | unparsed | unparsed | unparsed | unparsed |
| `open_braces_only` | two thousand opening braces | `{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{{` … (2000 characters) | unparsed | unparsed | unparsed | unparsed | unparsed |
| `deeply_nested` | an object nested a hundred thousand deep | `{"a":{"a":{"a":{"a":{"a":{"a":{"a":{"a":` … (600002 characters) | unparsed | unparsed | unparsed | unparsed | unparsed |
| `both_keys` | one object with a code and an exponent amount | `{"ncm_8": "84713012", "primary_tax_brl": 1e2, "abstain": false}` | 84713012 | 84713012 | 84713012 | 84713012 | 1E+2 |

<!-- END GENERATED: strict-json-consequences -->
