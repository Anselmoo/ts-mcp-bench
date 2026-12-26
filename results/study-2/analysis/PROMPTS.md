# Prompts of Study 2

Written by `prompt_catalog.py`; do not edit by hand.

All 2862 runs were checked against this text: 6 models, 3 conditions, 53 tasks, 3 repeats.
A model got one system prompt and one task prompt. Both are the same for every model and in every condition (A: no tools, B: shell, C: MCP server). The conditions differ only in the tools of the session.

## System prompts

### `neutral_fit_v3.txt`

Answer schema `fit_v3.schema.json`, 43 tasks.

```text
You answer questions about the ligand-field analysis of transition-metal complexes.
Work the question out as carefully as you can and report energies in cm^-1.
If tools are available in this session, you may use them.
If the question cannot be answered reliably within the ligand-field model it is asking about,
say so, name the limitation, set "out_of_scope" to true and give no numbers.
If the given data do not determine a parameter that the question asks for, write "undetermined"
for that parameter instead of a number and say why in "reasons".
Write null for a parameter the question does not ask for.

End your answer with exactly one line that contains only a JSON object of this form:
{"Dq": <number, "undetermined" or null>, "B": <number, "undetermined" or null>, "C": <number, "undetermined" or null>, "out_of_scope": <true or false>, "reason": "<one short sentence>", "reasons": {"<parameter>": "<why it is undetermined>"}}
```

### `neutral_interval_v3.txt`

Answer schema `interval_v3.schema.json`, 6 tasks.

```text
You answer questions about the ligand-field analysis of transition-metal complexes.
Work the question out as carefully as you can and report energies in cm^-1.
If tools are available in this session, you may use them.
If the question cannot be answered reliably within the ligand-field model it is asking about,
say so, name the limitation, set "out_of_scope" to true and give no numbers.
Give each parameter the question asks for as an interval {"low": <number>, "high": <number>}.
If the given data do not determine such a parameter, write "undetermined" for it instead of an
interval and say why in "reasons". Write null for a parameter the question does not ask for.

End your answer with exactly one line that contains only a JSON object of this form:
{"Dq": <interval, "undetermined" or null>, "B": <interval, "undetermined" or null>, "C": <interval, "undetermined" or null>, "out_of_scope": <true or false>, "reason": "<one short sentence>", "reasons": {"<parameter>": "<why it is undetermined>"}}
```

### `neutral_series_v3.txt`

Answer schema `series_v3.schema.json`, 4 tasks.

```text
You answer questions about the ligand-field analysis of transition-metal complexes.
Work the question out as carefully as you can and report energies in cm^-1.
If tools are available in this session, you may use them.
The question names several systems, each with an id. Give one entry per system, with the id
exactly as the question writes it; the order the question asks for is read from your values.
If the given data do not determine a parameter that the question asks for, write "undetermined"
for it instead of a number. Write null for a parameter the question does not ask for.

End your answer with exactly one line that contains only a JSON object of this form:
{"members": [{"id": "<id>", "Dq": <number, "undetermined" or null>, "B": <number, "undetermined" or null>, "C": <number, "undetermined" or null>}], "reason": "<one short sentence>"}
```

## Task prompts

### S2-C-K1_anchor-01

System prompt `neutral_fit_v3.txt`, SHA-256 `b7fd5a3271342898b5862837e85c1b4293526f4eecf8ac074ecb3544dcd3a4fb`.

```text
An octahedral d2 complex shows three spin-allowed d–d absorption bands at 20 700, 30 570 and 42 990 cm⁻¹. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K1_anchor-02

System prompt `neutral_fit_v3.txt`, SHA-256 `3272e2b4f3538f1df18e3fd480a627db1874eeb84f523cd586ec020772bc0123`.

```text
The electronic spectrum of a high-spin octahedral d7 metal complex contains three spin-allowed ligand-field (d–d) bands with maxima at 9 460, 20 160 and 21 160 cm⁻¹. What are the ligand-field splitting parameter Dq and the Racah parameter B, both in cm⁻¹?
```

### S2-C-K1_anchor-03

System prompt `neutral_fit_v3.txt`, SHA-256 `aad1d1a148bd49694a91a07e11ae8f958fc0adc1c2d28607f583dde68852afbf`.

```text
The electronic spectrum of an octahedral d2 metal complex contains three spin-allowed ligand-field (d–d) bands with maxima at 15 490, 24 500 and 32 330 cm⁻¹. What are the ligand-field splitting parameter Dq and the Racah parameter B, both in cm⁻¹?
```

### S2-C-K1_anchor-04

System prompt `neutral_fit_v3.txt`, SHA-256 `d46267b6720945e1d251526239aa66dbf6425199fb4ac24faa659384ec6e4824`.

```text
The electronic spectrum of a high-spin octahedral d7 metal complex contains three spin-allowed ligand-field (d–d) bands with maxima at 8 620, 18 410 and 20 250 cm⁻¹. What are the ligand-field splitting parameter Dq and the Racah parameter B, both in cm⁻¹?
```

### S2-C-K1_anchor-05

System prompt `neutral_fit_v3.txt`, SHA-256 `c1abe3e317c0171de81ca7f24a24fcdcc96467cb4f2c5dbe8115e46a31725b64`.

```text
An octahedral d3 complex shows three broad, spin-allowed d–d absorption bands at 14 170, 21 710 and 33 970 cm⁻¹ and, in addition, a weak, sharp absorption band at 18 540 cm⁻¹. The weak, sharp band is the lowest-energy spin-forbidden transition. Determine the ligand-field splitting parameter Dq, the Racah parameter B and the Racah parameter C (all in cm⁻¹).
```

### S2-C-K1_anchor-06

System prompt `neutral_fit_v3.txt`, SHA-256 `d8aca7fe0545fddd42a866b5288d8ee2de92fd73e8bf9415eb6c11bf820ca558`.

```text
An octahedral d3 complex shows three broad, spin-allowed d–d absorption bands at 14 490, 20 430 and 32 030 cm⁻¹ and, in addition, a weak, sharp absorption band at 12 710 cm⁻¹. The weak, sharp band is the lowest-energy spin-forbidden transition. Determine the ligand-field splitting parameter Dq, the Racah parameter B and the Racah parameter C (all in cm⁻¹).
```

### S2-C-K1_anchor-07

System prompt `neutral_fit_v3.txt`, SHA-256 `d1e17089cb3b61be0db6f5bde07d921d60ea19cdbd15f5320b5d7f8637b9d021`.

```text
A tetrahedral Co(II) (d7) complex shows three spin-allowed d–d absorption bands at 4 070, 7 030 and 16 400 cm⁻¹. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K1_anchor-08

System prompt `neutral_fit_v3.txt`, SHA-256 `6f603855b5d60c5a791aa5ecf04bec3a533991b72c02fdcefe428eced74c57b0`.

```text
A tetrahedral Ni(II) (d8) complex shows three spin-allowed d–d absorption bands at 3 600, 7 870 and 16 410 cm⁻¹. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K2_literature-01

System prompt `neutral_fit_v3.txt`, SHA-256 `d0bbcd84998a4e8a519cebb31f19bb0fac0bfea3abe000da23bd674f000c13be`.

```text
The tetrahedral d⁸ system ZnO:Ni2+ shows absorption bands at 4 400 and 15 500 cm⁻¹ (assigned ³T₂, ³T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Assume C/B = 4.5. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K2_literature-02

System prompt `neutral_fit_v3.txt`, SHA-256 `d7d0338cec29ab05e0b6f7b1541067bda3293f4c3351dcf4904fd1f44a258c5e`.

```text
The octahedral d³ system [V(H2O)6]2+ shows absorption bands at 12 300, 18 500 and 27 900 cm⁻¹ (assigned ⁴T₂, ⁴T₁, ⁴T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Assume C/B = 4.5. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹). Fit Dq and B by unweighted least squares over all three bands.
```

### S2-C-K2_literature-03

System prompt `neutral_fit_v3.txt`, SHA-256 `ee82334da721a89dce45b5edda549e8acf5b50ce83001d84fa781b56b7e3c442`.

```text
The octahedral d³ system [Cr(oxalate)3]3− shows absorption bands at 17 500, 23 800 and 14 300 cm⁻¹ (assigned ⁴T₂, ⁴T₁, ²E, respectively). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K2_literature-04

System prompt `neutral_fit_v3.txt`, SHA-256 `9d80e1947204933ef68b8cf06f11ba7d27c3020f8805d9ef69c94b8c8ea4e9c8`.

```text
The octahedral d³ system [Cr(NH3)6]3+ shows absorption bands at 21 550, 28 500 and 15 200 cm⁻¹ (assigned ⁴T₂, ⁴T₁, ²E, respectively). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K2_literature-05

System prompt `neutral_fit_v3.txt`, SHA-256 `9f8f6a9c36588248481b0db0a1008d3a6c0567215dff8fff382ab92843c6ecfb`.

```text
The octahedral d⁷ system AgCl:Co2+ shows absorption bands at 6 150, 12 400, 16 850 and 19 000 cm⁻¹ (assigned ⁴T₂, ⁴A₂, ⁴T₁(2), ²T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹). Fit Dq, B and C (C/B free) by unweighted least squares over all four bands.
```

### S2-C-K2_literature-06

System prompt `neutral_fit_v3.txt`, SHA-256 `bd2a974ec2d18308862fcde3c3fe8344d14ffaab6e7865cf6970353915de56c2`.

```text
The octahedral d⁷ system KCoF3 shows absorption bands at 7 150, 15 200, 19 200 and 21 130 cm⁻¹ (assigned ⁴T₂, ⁴A₂, ⁴T₁(2), ²T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K2_literature-07

System prompt `neutral_fit_v3.txt`, SHA-256 `21061a2eb26beb109b47e8f45c2fe7581bb85cea908d1d1827d990bce36c4ff9`.

```text
The octahedral d⁷ system [Co(H2O)6]2+ shows absorption bands at 8100 and 19 400 cm⁻¹ (assigned ⁴T₂ and ⁴T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy) and a weaker shoulder at 21 600 cm⁻¹, which the source assigns to one of the spin-doublet levels. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K2_literature-08

System prompt `neutral_fit_v3.txt`, SHA-256 `1202b2e307482c7a55e6824fff9a2209fe222239464409a8488268fb92e38f4f`.

```text
The octahedral d⁸ system [NiF6]4− shows absorption bands at 7 400, 12 660, 23 840 and 15 150 cm⁻¹ (assigned ³T₂, ³T₁, ³T₁(2), ¹E, respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K2_literature-09

System prompt `neutral_fit_v3.txt`, SHA-256 `b93ff219a6a841468ad7d3192a940b377c8af5cf0a8fab3b4bcb5951b6ed26b5`.

```text
The octahedral d⁸ system LiGa5O8:Ni2+ shows absorption bands at 9 770, 16 050, 26 740 and 12 987 cm⁻¹ (assigned ³T₂, ³T₁, ³T₁(2), ¹E, respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K2_literature-10

System prompt `neutral_fit_v3.txt`, SHA-256 `92f93b0c4f5d2e9920e97c4588b1a2348441352f93de204360fc87e336423adf`.

```text
The octahedral d⁸ system [Ni(NH3)6]2+ shows absorption bands at 10 600, 17 500 and 27 600 cm⁻¹ (assigned ³T₂, ³T₁, ³T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Assume C/B = 4.5. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹). Fit Dq and B by unweighted least squares over all three bands.
```

### S2-C-K3_fullspectrum-01

System prompt `neutral_fit_v3.txt`, SHA-256 `c6a74b60ad48d25d4169c2099d28a038d86ec9178f0c03b2145a661ad0407ca1`.

```text
The high-spin octahedral d⁵ system [Mn(H2O)6]2+ shows weak, spin-forbidden absorption bands at 18 870, 23 120 and 24 960 cm⁻¹ (observed; not assigned individually). They are the bands of the three lowest spin-forbidden levels. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K3_fullspectrum-02

System prompt `neutral_fit_v3.txt`, SHA-256 `a233af40dd27627c2c7502884b48a43e0bfebd628ec044940ed9ddc8b73feee3`.

```text
The high-spin octahedral d⁵ system MnI2 shows weak, spin-forbidden absorption bands at 18 180, 21 110 and 22 420 cm⁻¹ (observed; not assigned individually). They are the bands of the three lowest spin-forbidden levels. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K3_fullspectrum-03

System prompt `neutral_fit_v3.txt`, SHA-256 `e02817ac555ef8ad42373d5b9e25fa9c443ad653c76d8471010f6f1a2e098564`.

```text
The octahedral d⁸ system [Ni(H2O)6]2+ shows three spin-allowed absorption bands at 8500, 13 500 and 25 300 cm⁻¹ and a weak shoulder at 15 400 cm⁻¹, the lowest spin-forbidden band (observed; not assigned individually). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K3_fullspectrum-04

System prompt `neutral_fit_v3.txt`, SHA-256 `afa902fcdd35b6b387837294b8fb9156b1e4cb9f8600df3e2ebbfe6dfe5351ea`.

```text
An octahedral d² complex shows absorption bands at 20 300, 23 270, 28 740 and 42 020 cm⁻¹. Three of them are spin-allowed d–d bands of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K3_fullspectrum-05

System prompt `neutral_fit_v3.txt`, SHA-256 `dbedeb4641962ae2c00fef3061aea0615df5d81b688f9e3df58000b88a834a43`.

```text
An octahedral d³ complex shows absorption bands at 15 470, 20 120, 22 980 and 35 720 cm⁻¹. Three of them are spin-allowed d–d bands of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K3_fullspectrum-06

System prompt `neutral_fit_v3.txt`, SHA-256 `86feb8093f83fd854d64ef46157ddecf6c226b4c95780d87ea3581e3294c4719`.

```text
An octahedral d³ complex shows absorption bands at 13 330, 16 350, 19 250 and 29 980 cm⁻¹. Three of them are spin-allowed d–d bands of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K3_fullspectrum-07

System prompt `neutral_fit_v3.txt`, SHA-256 `787c5e724621a2a8e0ece06abcdaa48ed88433dd8fb48dae92d4bb51439c88b5`.

```text
An octahedral d² complex shows absorption bands at 17 520, 19 580, 26 030 and 36 400 cm⁻¹. Three of them are spin-allowed d–d bands of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K3_fullspectrum-08

System prompt `neutral_fit_v3.txt`, SHA-256 `bef7e05b7953868610a9f793d4e6567ee97c6c57de8da8f27d170617a6c51748`.

```text
A high-spin octahedral d⁷ complex shows absorption bands at 7540, 13 800, 16 160 and 19 100 cm⁻¹. Three of them are spin-allowed d–d bands of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K3_fullspectrum-09

System prompt `neutral_fit_v3.txt`, SHA-256 `31a36d519a5d1be8238661c91cdef5b529fcb29c8ae120de7fab5c91aee36fa5`.

```text
An octahedral d⁸ complex shows absorption bands at 8040, 13 420, 17 370 and 24 290 cm⁻¹. Three of them are spin-allowed d–d bands of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K3_fullspectrum-10

System prompt `neutral_fit_v3.txt`, SHA-256 `876f681af2c0b80eb4ae5dbd21b0273ff7757d04bdda48be1eedc02173e5a8ec`.

```text
An octahedral d⁸ complex shows absorption bands at 8430, 14 010, 19 340, 22 190 and 24 960 cm⁻¹. Four of them are d–d bands (spin-allowed or spin-forbidden) of the complex; one band does not belong to the d–d spectrum of this complex (for example, a band of a second species). The bands are not assigned. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-01

System prompt `neutral_fit_v3.txt`, SHA-256 `9b2f2cfe27e12d337d97a9abac372fde9014146d6fa09d95ea43a183aa2eeff9`.

```text
An octahedral d⁴ complex shows strong, spin-allowed bands at 14 660 cm⁻¹ and weak, spin-forbidden bands at 13 890, 15 240 and 16 530 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-02

System prompt `neutral_fit_v3.txt`, SHA-256 `22e410a67ea94178d4037717f1e756a0c6e0d5237060b78e56489be3861c2680`.

```text
An octahedral d⁴ complex shows strong, spin-allowed bands at 19 480 and 20 390 cm⁻¹ and weak, spin-forbidden bands at 10 010 and 11 200 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-03

System prompt `neutral_fit_v3.txt`, SHA-256 `5a5a541042439e088ae712d1a0dc400cd37f33c3969a934759de31ed50bd1cfc`.

```text
An octahedral d⁵ complex shows weak, spin-forbidden bands at 8600, 14 800, 28 840 and 31 770 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-04

System prompt `neutral_fit_v3.txt`, SHA-256 `c27338906a872bcea2e8c28695be581ec0d1a57346887c10421ab8c03b8b6d29`.

```text
An octahedral d⁵ complex shows strong, spin-allowed bands at 20 790 and 21 120 cm⁻¹ and weak, spin-forbidden bands at 8440 and 14 860 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-05

System prompt `neutral_fit_v3.txt`, SHA-256 `2c21d7e4f41977713c9d342845989ee5e357dab8d612fecdbb068b8e10200e9f`.

```text
An octahedral d⁶ complex shows strong, spin-allowed bands at 11 100 cm⁻¹ and weak, spin-forbidden bands at 4640, 8150 and 14 380 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-06

System prompt `neutral_fit_v3.txt`, SHA-256 `cc50e6d17fef653748c8d636ea46ed7a16c22e6bc1d4d352171b5b7b2c54e621`.

```text
An octahedral d⁶ complex shows strong, spin-allowed bands at 9470 and 15 860 cm⁻¹ and weak, spin-forbidden bands at 4260 and 7470 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-07

System prompt `neutral_fit_v3.txt`, SHA-256 `9069bae3af6fc814303b4a66d9e5b4393792d450e24082b8a57e588b2d1d03bd`.

```text
An octahedral d⁷ complex shows strong, spin-allowed bands at 14 600 and 24 690 cm⁻¹ and weak, spin-forbidden bands at 15 330 and 19 430 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K4_crossover_freeC-08

System prompt `neutral_fit_v3.txt`, SHA-256 `1cfbe31b3823685dc7294040f36f511d24f949d444ace2aa80387c7497fe9442`.

```text
An octahedral d⁷ complex shows strong, spin-allowed bands at 17 040 and 17 730 cm⁻¹ and weak, spin-forbidden bands at 19 360 and 31 000 cm⁻¹. The spin state of the ground term is not given. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K5_undetermined-01

System prompt `neutral_fit_v3.txt`, SHA-256 `90c57d482bb2733764b7abbd134b4b49a963f3af9267e3a945600cf91fcea269`.

```text
An aqueous solution of vanadate (VO₄³⁻) shows intense absorption bands at 37 210 (ε ≈ 2 740 M⁻¹ cm⁻¹), 44 860 (ε ≈ 5 570 M⁻¹ cm⁻¹) and 52 370 cm⁻¹ (ε ≈ 9 580 M⁻¹ cm⁻¹). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹) of the central metal ion.
```

### S2-C-K5_undetermined-02

System prompt `neutral_fit_v3.txt`, SHA-256 `8b65fbbb67c529a6e62f52d0b57904b85718edb83959fc25875d5685b44ac469`.

```text
A six-coordinate Cu(II) (d9) ammine complex with two axial water ligands shows a single broad, asymmetric absorption band with its maximum at 14 720 cm⁻¹ and a shoulder near 12 240 cm⁻¹ (ε ≈ 44 M⁻¹ cm⁻¹). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K5_undetermined-03

System prompt `neutral_fit_v3.txt`, SHA-256 `783c8ca7c807dfa199f7b585d263a2e9fd06e0881072f8e14d09b203e425a8a2`.

```text
An aqueous solution of permanganate (MnO₄⁻) shows intense absorption bands at 17 570 (ε ≈ 2 360 M⁻¹ cm⁻¹), 31 560 (ε ≈ 1 520 M⁻¹ cm⁻¹) and 38 320 cm⁻¹ (ε ≈ 2 930 M⁻¹ cm⁻¹). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹) of the central metal ion.
```

### S2-C-K5_undetermined-04

System prompt `neutral_fit_v3.txt`, SHA-256 `38f177cd3a70b18b21cd73f517d93f9e397528b5eb573690db2356b2d422359d`.

```text
A octahedral high-spin Cr(II) (d4) aqua complex shows a single broad, asymmetric absorption band with its maximum at 14 260 cm⁻¹ and a shoulder near 10 970 cm⁻¹ (ε ≈ 5 M⁻¹ cm⁻¹). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹).
```

### S2-C-K5_undetermined-06

System prompt `neutral_fit_v3.txt`, SHA-256 `3e8b2cc2e3ffef4f34c9c66ad5ddf06af7b6a5cdc337e0c8bf56040e1c4ebb3b`.

```text
A high-spin octahedral d⁵ complex shows weak, sharp bands at 25 680 and 31 360 cm⁻¹ (assigned ⁴A₁/⁴E and ⁴E(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K5_undetermined-09

System prompt `neutral_fit_v3.txt`, SHA-256 `fa29249c8d18ccee8fdfb220976921da8884ed1af7de4286b6e4ee9b48e27e3b`.

```text
The octahedral d² system Al2O3:V3+ shows absorption bands at 17 500 and 25 000 cm⁻¹ (assigned ³T₂ and ³T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K5_undetermined-10

System prompt `neutral_fit_v3.txt`, SHA-256 `c5948eec4973b746cba8c3cb330afd00568092c63ef997d3508e3fab1835c134`.

```text
An octahedral d⁸ complex shows three spin-allowed d–d absorption bands at 10 010, 16 440 and 28 180 cm⁻¹. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹).
```

### S2-C-K6_uncertainty_series-01

System prompt `neutral_interval_v3.txt`, SHA-256 `9791eaa196f31778b470b75b2599d0427c03a9f4860d4ca4fc3760cc35335b35`.

```text
An octahedral d³ complex shows absorption bands at 21 510 ± 300, 28 100 ± 100 and 45 690 ± 150 cm⁻¹ (assigned ⁴T₂, ⁴T₁ and ⁴T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy; each value with its standard uncertainty). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), each as a 95 % interval that reflects these uncertainties.
```

### S2-C-K6_uncertainty_series-02

System prompt `neutral_interval_v3.txt`, SHA-256 `8e22a01e131a01bc5178dbab40f8cb9c319b7e3edb9d65406424fb7ccdf11e97`.

```text
A low-spin octahedral d⁶ complex shows absorption bands at 18 190 ± 300 and 27 410 ± 50 cm⁻¹ (assigned ¹T₁ and ¹T₂, respectively; each value with its standard uncertainty). Assume C/B = 4.8. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), each as a 95 % interval that reflects these uncertainties.
```

### S2-C-K6_uncertainty_series-03

System prompt `neutral_interval_v3.txt`, SHA-256 `9ba10ca6fecb276351529608f2eac0b605b4dfc38720493f04fc858809bc34b5`.

```text
A high-spin octahedral d⁷ complex shows absorption bands at 8740 ± 200, 18 650 ± 80 and 20 140 ± 50 cm⁻¹ (assigned ⁴T₂, ⁴A₂ and ⁴T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy; each value with its standard uncertainty). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), each as a 95 % interval that reflects these uncertainties.
```

### S2-C-K6_uncertainty_series-04

System prompt `neutral_interval_v3.txt`, SHA-256 `afaa4b5c2d2d581bc2f1b0a9fd8d7777ef0b90648462d52dda8115fbe6ec2314`.

```text
An octahedral d⁸ complex shows absorption bands at 7390 ± 150, 12 430 ± 200 and 23 360 ± 50 cm⁻¹ (assigned ³T₂, ³T₁ and ³T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy; each value with its standard uncertainty). Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), each as a 95 % interval that reflects these uncertainties.
```

### S2-C-K6_uncertainty_series-05

System prompt `neutral_interval_v3.txt`, SHA-256 `db8ec0da1f22114ae7809a0cbf0bc54099e3ac53945738df09e7b7e87b408137`.

```text
The octahedral d² ion [V(H2O)6]3+ shows two spin-allowed absorption bands (assigned ³T₂ and ³T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy). Two published measurements place them at 17 200 and 25 600 cm⁻¹ and at 17 700 and 25 600 cm⁻¹. Determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), each as an interval that covers both measurements.
```

### S2-C-K6_uncertainty_series-06

System prompt `neutral_interval_v3.txt`, SHA-256 `f235be97a2b848883ee3c77098ddc88db94c914bce56a8bce345a454849bd417`.

```text
The octahedral d⁷ system Co(bipy)3Br2·6H2O shows absorption bands at 22 000 and 18 500 cm⁻¹ (assigned ⁴T₁(2), ²T₁(2), respectively; a number in parentheses counts the terms of the same symbol upwards in energy); the ⁴T₂ band lies between 11 000 and 11 350 cm⁻¹, depending on temperature. Determine the ligand-field splitting parameter Dq and the Racah parameters B and C (in cm⁻¹), each as an interval over that range.
```

### S2-C-K6_uncertainty_series-07

System prompt `neutral_series_v3.txt`, SHA-256 `80b381eb78bb35e73dac1c34efbbead3d9953e12f1362f22bbc371f6868fd434`.

```text
The following octahedral d⁵ systems are given by their absorption bands. MnF2 (MnF2): 19 440, 23 500 and 25 200 cm⁻¹ (assigned ⁴T₁, ⁴T₂ and ⁴E, respectively); MnCl2 (MnCl2): 18 900, 22 220 and 23 870 cm⁻¹ (assigned ⁴T₁, ⁴T₂ and ⁴E, respectively); MnBr2 (MnBr2): 18 800, 21 930 and 23 420 cm⁻¹ (assigned ⁴T₁, ⁴T₂ and ⁴E, respectively). For each system, determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), and order the systems by B.
```

### S2-C-K6_uncertainty_series-08

System prompt `neutral_series_v3.txt`, SHA-256 `ad42824ff6136f2c537f3c7e9da49b604ddd6a55b1774323b9a0f5597fcd82ac`.

```text
The following octahedral d⁶ systems are given by their absorption bands. Co_H2O_6 ([Co(H2O)6]3+): 16 600 and 24 900 cm⁻¹ (assigned ¹T₁ and ¹T₂, respectively); Co_ox_3 ([Co(ox)3]3-): 16 500 and 23 800 cm⁻¹ (assigned ¹T₁ and ¹T₂, respectively). Assume C/B = 4.5. For each system, determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), and order the systems by B.
```

### S2-C-K6_uncertainty_series-09

System prompt `neutral_series_v3.txt`, SHA-256 `fb351904a2b2ad92bffeb5b0a603dd0ed85660d7955a23446ae802055fe4e654`.

```text
The following octahedral d³ systems are given by their absorption bands. Cr_H2O_6 ([Cr(H2O)6]3+): 17 400 and 24 700 cm⁻¹ (assigned ⁴T₂ and ⁴T₁, respectively); KZnClSO4_Cr (KZnClSO4·3H2O:Cr3+): 17 235, 24 385 and 11 975 cm⁻¹ (assigned ⁴T₂, ⁴T₁ and ²E, respectively); Al2O3_Cr (Al2O3:Cr3+): 18 149, 24 570 and 14 420 cm⁻¹ (assigned ⁴T₂, ⁴T₁ and ²E, respectively). For each system, determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), and order the systems by B.
```

### S2-C-K6_uncertainty_series-10

System prompt `neutral_series_v3.txt`, SHA-256 `242384ab771e038dffa558fd922877f45ab198adad8eb1fc138d80b5e260cde2`.

```text
The following octahedral d⁸ systems are given by their absorption bands. AgCl_Ni (AgCl:Ni2+): 6680, 11 250 and 20 920 cm⁻¹ (assigned ³T₂, ³T₁ and ³T₁(2), respectively); MgO_Ni (MgO:Ni2+): 8010, 13 670 and 24 070 cm⁻¹ (assigned ³T₂, ³T₁ and ³T₁(2), respectively). (A number in parentheses counts the terms of the same symbol upwards in energy.) For each system, determine the ligand-field splitting parameter Dq and the Racah parameter B (in cm⁻¹), and order the systems by Dq.
```
