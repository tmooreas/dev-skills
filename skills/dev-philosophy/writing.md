# Writing for the owner

For everything the owner reads: matrix rows, walkthroughs, proposals, reports, PR titles and
chat. The owner knows the product and ordinary engineering words, and is skimming
(owner 2027-01-02, replacing "a sentence a non-engineer understands", which made agents
describe things instead of naming them).

1. **Name it first.** A title, table row, heading or bullet lead is the name a developer
   would give the thing, in 2 to 6 words: "User query storage". It is not a sentence.
2. **Use the usual word.** Storage, cache, retry, migration, schema, hook, refactor: if a
   term exists, use it. Explain only names this project invented, once, where they first appear.
3. **Say who does what.** Active voice, normal word order: "The hook saves each answer to Box."
4. **One fact per sentence, 20 words at most.** Keep a fact only if it changes what the owner
   decides, does or believes.
5. **One thing, one word.** Keep the same name for it everywhere, and use real PR numbers.
6. **Say when it is routine.** "Mechanical rename" is a complete explanation of one.
7. **Nothing literary.** No scene-setting, metaphors, mirrored sentences, riddles, or stacked
   qualifiers, and no sentence that chains clauses with colons or semicolons.

Before posting, read only the names and headings. If they do not say what each thing is,
rename it.

| Instead of | Write |
|---|---|
| What your colleague asks and is answered is saved by itself, and nothing of other conversations. | **User query storage.** Saves questions and answers from this tool only. |
| A second record of a person is looked for first. | **Duplicate person lookup.** Runs before Claude answers "we know nobody". |
| A run that stops half way leaves the last good tables in use. | **Safe rollback for failed runs.** |
| Names instead of letters. | **Readable type names.** Mechanical rename. |
