# Task 003-05 — SEC-19 evidence (AC-4.5, AC-4.6, AC-4.8, AC-4.9 input, AC-4.10)

Hand-back evidence of Task 003-05. The raw JSON lines stay outside the repository; this file
holds the summaries and lists that Tasks 003-10 and 003-11 read.

## Run

- Date: 2026-12-03. Branch `task-003-redos-residuals-decision-spike`, `HEAD` `e1cc417`.
- Tool: `scripts/redos_sweep.py` (Task 003-01, with the AC-4.4 rule for a kill at `n = 16`).
- Runtimes: Python 3.14.8, Node v24.22.1 (`--no-regexp-tier-up`).
- Base: `0efbcf9`; base TS from a `0efbcf9` build in a git worktree outside the repository.
- Seed `20261203` (tool default), sample size 30,000.
- Host: 14 cores. Steps 1 to 3 ran with a Bluetooth daemon at 98 % of one core and a
  virtual machine at 75 %, load average 3 to 6. The operator stopped both; the re-timings of
  step 3 and step 4 ran with load average 3.5 to 4.5 (a backup process at 60 % of one core).
- Wall time: step 1 277 s; step 2 sample 11 s, timing 425 s; step 3 timing 658 s, five accept
  vectors 69 s; quiet re-timing 180 s; step 4 23 s.

## Step 1 — AC-4.5, the new rejects

Summary: `{"patterns": 32, "meets": 26, "miss": 4, "not_measured": 2, "error": 0}`.

The 26 `reject-t3-sec19-*` vectors: 26 of 26 meet the bar.

- `reject-t3-sec19-gap4-class-bounded-group`: meets
  - py: meets, `path0-all`, n = 128, 62.441 → 462.904 ms, ratio 7.41
  - node: meets, `path0-rep2`, n = 256, 20.507 → 138.625 ms, ratio 6.76
- `reject-t3-sec19-gap4-group-bounded-group`: meets
  - py: meets, `path0-pair1-2`, n = 128, 28.751 → 222.691 ms, ratio 7.75
  - node: meets, `path0-pair0-2`, n = 256, 65.517 → 512.774 ms, ratio 7.83
- `reject-t3-sec19-gap4-groups-bounded-run`: meets
  - py: meets, `units2:a,-a`, n = 256, 39.455 → 301.073 ms, ratio 7.63
  - node: meets, `path0-all`, n = 256, 52.336 → 409.644 ms, ratio 7.83
- `reject-t3-sec19-gap4-dot-star-alternation`: meets
  - py: meets, `units2:a,secret`, n = 64, 16.16 → 124.501 ms, ratio 7.7
  - node: meets, `units:password+secret`, n = 64, 20.783 → 131.13 ms, ratio 6.31
- `reject-t3-sec19-gap6-rotation`: meets
  - py: meets, `path0-rep0`, n = 256, 23.07 → 175.575 ms, ratio 7.61
  - node: meets, `unit:ab`, n = 512, 22.502 → 163.123 ms, ratio 7.25
- `reject-t3-sec19-gap6-rotation-dollar`: meets
  - py: meets, `path0-pair1-2`, n = 256, 24.573 → 182.838 ms, ratio 7.44
  - node: meets, `path0-all`, n = 512, 44.885 → 332.878 ms, ratio 7.42
- `reject-t3-sec19-res7-dot-star-group-dollar`: meets
  - py: meets, `units2:a,secret`, n = 64, 18.863 → 143.981 ms, ratio 7.63
  - node: meets, `unit:secret`, n = 128, 14.603 → 103.813 ms, ratio 7.11
- `reject-t3-sec19-res7-dot-star-group-x`: meets
  - py: meets, `units:a+b`, n = 256, 84.704 → 653.982 ms, ratio 7.72
  - node: meets, `units2:a,b`, n = 512, 83.844 → 624.489 ms, ratio 7.45
- `reject-t3-sec19-res7-nonspace-group-dollar`: meets
  - py: meets, `unit:@`, n = 256, 22.119 → 173.828 ms, ratio 7.86
  - node: meets, `units:a+@`, n = 512, 86.148 → 667.068 ms, ratio 7.74
- `reject-t3-sec19-res7-class-group-bang`: meets
  - py: meets, `path0-all`, n = 128, 58.635 → 459.629 ms, ratio 7.84
  - node: meets, `unit:a`, n = 512, 19.903 → 142.895 ms, ratio 7.18
- `reject-t3-sec19-res8-letter-group`: meets
  - py: meets, `unit:a`, n = 1024, 90.706 → 713.381 ms, ratio 7.86
  - node: meets, `unit:a`, n = 512, 20.511 → 146.468 ms, ratio 7.14
- `reject-t3-sec19-res8-dot-star-group`: meets
  - py: meets, `unit:a`, n = 512, 89.771 → 671.552 ms, ratio 7.48
  - node: meets, `path0-all`, n = 256, 22.962 → 163.979 ms, ratio 7.14
- `reject-t3-sec19-res8-nonspace-group`: meets
  - py: meets, `path0-rep0`, n = 512, 88.238 → 655.782 ms, ratio 7.43
  - node: meets, `path0-all`, n = 256, 24.163 → 176.032 ms, ratio 7.29
- `reject-t3-sec19-res9-lookahead-bounded`: meets
  - py: meets, `path0-all`, n = 128, 48.363 → 378.741 ms, ratio 7.83
  - node: meets, `path0-pair0-1`, n = 256, 64.689 → 448.377 ms, ratio 6.93
- `reject-t3-sec19-res9-group-lookahead`: meets
  - py: meets, `path0-all`, n = 128, 49.261 → 385.661 ms, ratio 7.83
  - node: meets, `units:a+c`, n = 512, 87.298 → 617.36 ms, ratio 7.07
- `reject-t3-sec19-res9-lookahead-alternation`: meets
  - py: meets, `units2:a,secret`, n = 128, 69.739 → 536.362 ms, ratio 7.69
  - node: meets, `units2:a,password`, n = 128, 34.895 → 241.428 ms, ratio 6.92
- `reject-t3-sec19-d13-absorbed-before-pair`: meets
  - py: meets, `path0-pair0-2`, n = 512, 40.183 → 280.663 ms, ratio 6.98
  - node: meets, `path0-pair0-2`, n = 512, 57.687 → 424.887 ms, ratio 7.37
- `reject-t3-sec19-d13-alternation-group`: meets
  - py: meets, `path0-all`, n = 512, 86.012 → 691.592 ms, ratio 8.04
  - node: meets, `witness-0`, n = 512, 21.089 → 141.648 ms, ratio 6.72
- `reject-t3-sec19-d13-optional-group`: meets
  - py: meets, `units2:a,secret`, n = 64, 24.268 → 185.074 ms, ratio 7.63
  - node: meets, `units2:a,secret`, n = 128, 21.646 → 145.272 ms, ratio 6.71
- `reject-t3-sec19-d13-optional-trailing-repeat`: meets
  - py: meets, `path1-rep1`, n = 512, 80.659 → 617.826 ms, ratio 7.66
  - node: meets, `witness-0`, n = 512, 20.847 → 146.016 ms, ratio 7.0
- `reject-t3-sec19-d13-rotation-by-two`: meets
  - py: meets, `path0-rep0`, n = 256, 24.592 → 193.866 ms, ratio 7.88
  - node: meets, `units2:abc,ab`, n = 512, 23.407 → 178.809 ms, ratio 7.64
- `reject-t3-sec19-rule9-optional-trailing-bang`: meets
  - py: meets, `path1-all`, n = 512, 97.15 → 644.547 ms, ratio 6.63
  - node: meets, `path1-all`, n = 256, 21.225 → 150.775 ms, ratio 7.1
- `reject-t3-sec19-n1-nullable-branch-rotation`: meets
  - py: meets, `witness-0`, n = 256, 23.209 → 178.688 ms, ratio 7.7
  - node: meets, `path0-rep0`, n = 512, 20.854 → 160.347 ms, ratio 7.69
- `reject-t3-sec19-n1-nullable-branch-carry`: meets
  - py: meets, `path2-rep0`, n = 1024, 93.337 → 721.956 ms, ratio 7.73
  - node: meets, `path2-rep2`, n = 512, 18.533 → 141.346 ms, ratio 7.63
- `reject-t3-sec19-walkstop-group`: meets
  - py: meets, `witness-0`, n = 256, 69.847 → 499.416 ms, ratio 7.15
  - node: meets, `witness-0`, n = 128, 13.366 → 106.887 ms, ratio 8.0
- `reject-t3-sec19-walkstop-lookahead`: meets
  - py: meets, `witness-0`, n = 256, 68.711 → 497.28 ms, ratio 7.24
  - node: miss, `units2:-x,x-`, n = 4096, 82.975 → 315.133 ms, ratio 3.8

The walk-stop pair meets on the witness `(-x` + `a`×16`)^k` + `#`.
`reject-t3-sec19-walkstop-lookahead` meets in CPython only; V8 misses at 3.8. One runtime
suffices (AC-4.4).

The 6 `reject-t3-sec1-false-*` vectors, growth per doubling:

- `reject-t3-sec1-false-rule6-reading`: py miss 4.04; node miss 4.05
- `reject-t3-sec1-false-quadratic-optional`: py miss 3.83; node miss 3.83
- `reject-t3-sec1-false-chain-33`: py not_measured; node not_measured
- `reject-t3-sec1-false-groups-17`: py not_measured 1.02; node not_measured 1.28
- `reject-t3-sec1-false-paths-65`: py miss 4.03; node miss 3.69
- `reject-t3-sec1-false-walk-17th`: py miss 4.07; node miss 3.87

## Step 2 — AC-4.6, sample

Summary:

```json
{
 "patterns": 30000,
 "valid": 30000,
 "base_accept_work_reject": 54,
 "base_reject_work_accept": 72,
 "runtime_diff": 0
}
```

`runtime_diff` is 0. The over-rejected list (`base_accept_work_reject`) holds 54 patterns.
All 54 are timed, because `--subset 200` covers them:

`{"patterns": 54, "meets": 26, "miss": 14, "not_measured": 14, "error": 0}`

The 26 that meet are true rejects of patterns that `0efbcf9` accepts.

### Over-rejected list

- 1222 `b+x*(?:x+a|---)|(x-a|a|abb)ab-+`
  - meets; py meets 7.65; node meets 7.88
- 1411 `b*x+(?:((ba)+b|x*b+bb)?b)`
  - meets; py meets 7.67; node meets 6.84
- 1558 `$a{16,}(-*a\S+|b)[^a]`
  - not_measured; py not_measured 1.53; node not_measured 1.37
- 1666 `(-)*-{1}|a{0}(?!b+)|-+(?:-+xb)`
  - not_measured; py not_measured 2.41; node not_measured 1.6
- 2052 `^(?!-bb|x)xa|^b{3,}?-+|-*?(b?-+x)-?`
  - meets; py meets 7.81; node meets 7.64
- 2323 `x?[ab]*(?:x{32,36}-?--x|.(?:bx|b*|a+))-!`
  - meets; py meets 7.48; node meets 7.87
- 2756 `-\S{2,}(?:-*--)|b+`
  - miss; py miss 4.04; node miss 3.92
- 3329 `\S{1,}(?:[ab]b+|(x?))?a`
  - meets; py meets 7.5; node meets 7.57
- 3511 `-{8,}(?:a{1}[a-]?xa?|(x--|-x)*b?ax)`
  - miss; py miss 4.06; node miss 4.16
- 3958 `[a-]*x+?(?:x+?a)|a+-(?:b*xb|xx+?)`
  - meets; py meets 7.77; node meets 7.6
- 4930 `(?:[ab]*((?:$aaba+|$|\Sb*ab)(?:b)))a+!`
  - meets; py meets 6.2; node meets 6.9
- 5969 `^a+((-|a)+-a)|-{40}?-(axx)?x$`
  - miss; py miss 4.06; node miss 4.01
- 6110 `\S*(?:-*x|-ax)`
  - meets; py meets 7.73; node meets 7.58
- 6215 `\S{8}(-b{3,5})|x*(?:(?:x*|b+)b)`
  - meets; py meets 7.56; node meets 7.56
- 6687 `-?[a-][ab]*(((?:a{2}?x+a+))xb)*?$`
  - miss; py miss 3.94; node miss 4.01
- 7273 `[ab]+(?:\Sa+|xb(?:a)|(?:-|x))!`
  - meets; py meets 7.58; node meets 7.66
- 7917 `^(?:[^a]*|\Saax)|x{32,40}(xx+)?-!`
  - not_measured; py not_measured 1.22; node not_measured 1.15
- 7972 `^a{0,}(?:a{2,33}?b)|x*xx?\S+`
  - not_measured; py not_measured 1.97; node not_measured 1.69
- 7973 `\s{4}-*(?:-+-|-a*)|x?a?.{1,29}$-!`
  - not_measured; py not_measured 1.95; node not_measured 2.03
- 9457 `(?:-+-[ab]*a*)b{40,40}.b*`
  - meets; py meets 7.97; node meets 7.76
- 9933 `^x+(?:((?:a|b)?)-a|(?:x*?(?:x)))`
  - not_measured; py not_measured 1.03; node not_measured 0.77
- 10178 `[a-]*.(.a+x{4,5}-|x[a-]{32,})?b`
  - meets; py meets 7.27; node meets 6.46
- 10490 `\S*(?:b?a+b*a)|(ba|xb|-)+a+x+!`
  - miss; py miss 3.99; node miss 3.93
- 11622 `\sb+(?:(?:\S?(?=-ba|a*-)))!`
  - not_measured; py not_measured 1.71; node not_measured 1.56
- 12369 `\s\S*(?:a*(xx)xb|ba+.ax|(?:a|-)-)`
  - miss; py miss 3.89; node miss 3.91
- 12759 `[^a]?[a-].+([^a](?:x*xxx?|a{8,}x))x*`
  - miss; py miss 3.96; node miss 3.68
- 14098 `(-*(?:..-*b+))-+|(\sa-x|b??a?)a-?!`
  - meets; py meets 7.53; node meets 7.69
- 15260 `a*|[ab]*(b*a)`
  - not_measured; py not_measured 1.02; node not_measured 1.18
- 15358 `a*?(a*-)|(?:a{1}bb)`
  - meets; py meets 7.45; node meets 7.51
- 16384 `b*(?:b*b-)|-+(a|a)-a*$`
  - meets; py meets 7.7; node meets 6.91
- 16932 `a+(?:b?xb|a*a-)`
  - meets; py meets 7.63; node meets 7.68
- 17276 `x*(?:x?(b*|[a-]*|x*x{40}a)\s(?=b|-|b)a*)`
  - meets; py meets 7.74; node meets 9.57
- 17733 `^[^a]+((?:a?|bb+)--)-!`
  - miss; py miss 3.93; node miss 3.95
- 18238 `b*?(?:-aa|b*a)|(-|b+?|xax)?a-$`
  - meets; py meets 6.93; node meets 7.47
- 18864 `a*|x*((x*|bx-)?-?b)`
  - not_measured; py not_measured 0.95; node not_measured 1.51
- 19390 `^\s\Sb{16,}a+(a{32,34}-|-{2,3}-a)$`
  - not_measured; py not_measured 1.92; node not_measured 3.0
- 20967 `x*(?:(a|x)+x)`
  - miss; py miss 4.0; node miss 4.04
- 21128 `((?:x)\s+x[^a]a)+-x[^a]+(?:-{40,}b)`
  - not_measured; py not_measured 1.68; node not_measured 1.19
- 22159 `x?a+(^)(?:x+-ax|(a)+x)`
  - miss; py miss 3.99; node miss 3.84
- 23080 `(x|b-*)?-*-x|-?\S$.{0,}a?$`
  - miss; py miss 3.75; node miss 3.88
- 23542 `-*(^(\S+?(?:b-a))-|.)-*`
  - not_measured; py not_measured 1.48; node not_measured 0.98
- 24193 `(x\sb+(?:bb*b|----|xx)?)b-+x`
  - miss; py miss 3.98; node miss 3.98
- 24238 `.{3,20}|(?:[ab]-{16,})??-*a`
  - not_measured; py not_measured 0.99; node not_measured 1.5
- 25574 `x+(xx+)?-+|(?:a|-|b)-|-.x*x{1,1}!`
  - meets; py meets 7.77; node meets 7.73
- 25828 `a?x??.*(?:-+b)|(?:(b?--x*)-)b*`
  - meets; py meets 6.75; node meets 6.85
- 26798 `(?:b|x|a-)+-x|.*(?:a*?ba?a)`
  - meets; py meets 7.57; node meets 7.78
- 27042 `^(?:x*((?=b{16,30}b)xx*-)?)b`
  - not_measured; py not_measured 1.63; node not_measured 1.49
- 27416 `^(?!-*a|ab*|b*x)|xx*(b-b*|x+-b)`
  - meets; py meets 6.81; node meets 6.63
- 27447 `(x\S*(?:-a\S*-)?)a-$`
  - meets; py meets 7.74; node meets 7.61
- 27926 `b{32,}\S?(?:.|--+ba)?!`
  - miss; py miss 4.09; node miss 4.05
- 28002 `-(-{3,6}x)b|[ab]+(?:a+-)`
  - meets; py meets 7.41; node meets 7.44
- 28006 `-+(?:-*(x|-x)x*?)|$a`
  - meets; py meets 7.8; node meets 7.72
- 29483 `x(?:-*?.(?:[^a]{1}|a-ba*|(?:a+b))-+)a$`
  - miss; py miss 3.89; node miss 3.8
- 29870 `x*(x+b|bb)|(?=(?!x|x|b)a)!`
  - meets; py meets 7.7; node meets 7.16

### SEC-1 list (AC-4.9 input)

Shapes by the first two open repeats whose first sets overlap. The grouping is a heuristic: it
does not apply the AD-14 test that `0efbcf9` rejects the flat pair, so its group counts are
indicative.

Misses (14):

- G1 one repeat is a group or in a group: 8
  - 3511 `-{8,}(?:a{1}[a-]?xa?|(x--|-x)*b?ax)`
  - 5969 `^a+((-|a)+-a)|-{40}?-(axx)?x$`
  - 6687 `-?[a-][ab]*(((?:a{2}?x+a+))xb)*?$`
  - 12759 `[^a]?[a-].+([^a](?:x*xxx?|a{8,}x))x*`
  - 17733 `^[^a]+((?:a?|bb+)--)-!`
  - 20967 `x*(?:(a|x)+x)`
  - 23080 `(x|b-*)?-*-x|-?\S$.{0,}a?$`
  - 24193 `(x\sb+(?:bb*b|----|xx)?)b-+x`
- G2 rotation: whole set of a group repeat is absorbed by the other repeat: 1
  - 22159 `x?a+(^)(?:x+-ax|(a)+x)`
- G3 two open repeats overlap, none in a group: 4
  - 2756 `-\S{2,}(?:-*--)|b+`
  - 10490 `\S*(?:b?a+b*a)|(ba|xb|-)+a+x+!`
  - 12369 `\s\S*(?:a*(xx)xb|ba+.ax|(?:a|-)-)`
  - 29483 `x(?:-*?.(?:[^a]{1}|a-ba*|(?:a+b))-+)a$`
- G4 fewer than two overlapping open repeats: 1
  - 27926 `b{32,}\S?(?:.|--+ba)?!`

Not measured (14):

- G1 one repeat is a group or in a group: 6
  - 1558 `$a{16,}(-*a\S+|b)[^a]`
  - 7917 `^(?:[^a]*|\Saax)|x{32,40}(xx+)?-!`
  - 18864 `a*|x*((x*|bx-)?-?b)`
  - 21128 `((?:x)\s+x[^a]a)+-x[^a]+(?:-{40,}b)`
  - 23542 `-*(^(\S+?(?:b-a))-|.)-*`
  - 27042 `^(?:x*((?=b{16,30}b)xx*-)?)b`
- G2 rotation: whole set of a group repeat is absorbed by the other repeat: 1
  - 1666 `(-)*-{1}|a{0}(?!b+)|-+(?:-+xb)`
- G3 two open repeats overlap, none in a group: 5
  - 7972 `^a{0,}(?:a{2,33}?b)|x*xx?\S+`
  - 7973 `\s{4}-*(?:-+-|-a*)|x?a?.{1,29}$-!`
  - 9933 `^x+(?:((?:a|b)?)-a|(?:x*?(?:x)))`
  - 15260 `a*|[ab]*(b*a)`
  - 24238 `.{3,20}|(?:[ab]-{16,})??-*a`
- G4 fewer than two overlapping open repeats: 2
  - 11622 `\sb+(?:(?:\S?(?=-ba|a*-)))!`
  - 19390 `^\s\Sb{16,}a+(a{32,34}-|-{2,3}-a)$`

## Step 3 — AC-4.10, loosening

The loosened list (`base_reject_work_accept`) holds 72 patterns; all 72 are timed:
`{"patterns": 72, "meets": 1, "miss": 38, "not_measured": 33, "error": 0}` in the loaded run.

The one meet is 19852 `(.+ax?|(?:x)|(?:b))-*a`, V8 only, ratio 6.02 (CPython 4.0).

- Re-timed alone on the loaded host, V8: 3.92, 6.16, 4.23.
- Re-timed three times after the operator stopped the load, both runtimes: miss in each run.
  - run 1: py miss 3.97; node miss 4.12
  - run 2: py miss 3.96; node miss 4.1
  - run 3: py miss 3.99; node miss 3.89
- Analysis: the pattern is `.+ a x? -* a`. From one start, `.+` ends at each `a` in turn and
  `-*` scans the dash run after that `a`. The runs after distinct `a`s are disjoint, so one
  start costs O(n) and the search O(n²): growth 4 per doubling.
- Result: no defect. The 6.02 and 6.16 readings are host-load noise. With the re-timing, 0 of
  the 72 loosened patterns meet the bar.

20283 is `not_measured`; its loaded V8 ratio of 8.87 came from probes under 0.1 ms. Quiet run:
py not_measured 1.73; node not_measured 1.28.

The five accept vectors that `0efbcf9` rejects:
`{"patterns": 5, "meets": 0, "miss": 5, "not_measured": 0, "error": 0}`.

- `accept-t3-near-inlined-separator`: miss; py miss 3.81; node miss 3.81
- `accept-t3-path-lookahead`: miss; py miss 4.08; node miss 4.15
- `accept-t3-n4-req-class-b`: miss; py miss 4.02; node miss 3.84
- `accept-t3-n4-req-class-x`: miss; py miss 4.03; node miss 3.82
- `accept-t3-cap-absorbed-32nd-pin`: miss; py miss 3.98; node miss 3.64

### Loosened list

- 3 `(\S*[a-])b+-`
  - miss; py miss 4.01; node miss 3.74
- 51 `-*-x?x(?=x-|-*)!`
  - miss; py miss 3.94; node miss 3.99
- 775 `x(?!x(?=-))|((?:-|a))+?|(\S+a?a*)x*`
  - not_measured; py not_measured 0.85; node not_measured 1.05
- 1205 `[ab]{16,19}|(?:-+[^a]+)|x-+?(?:-)+`
  - not_measured; py not_measured 1.85; node not_measured 0.84
- 1401 `(([^a]*x|[a-]?-|(?:a*)))?-+--$`
  - miss; py miss 3.96; node miss 3.8
- 1873 `[a-]{4,}x(?:x*(?:[^a]?x*b?|\sb?(-)+x))`
  - miss; py miss 4.04; node miss 4.09
- 2823 `[ab]{8,9}b-((?:x+)|\S+-aa)b+!`
  - not_measured; py not_measured 1.92; node not_measured 1.93
- 2974 `b*?(ab)b*$`
  - miss; py miss 3.98; node miss 3.96
- 3248 `^(?:\s+)??x+(xa)x+!`
  - not_measured; py not_measured 1.47; node not_measured 1.49
- 3340 `(b*(?:a*-|b+?))b*|\S?!`
  - miss; py miss 3.66; node miss 3.87
- 4282 `^$b{1,10}?a|(?:.+b)a+b`
  - miss; py miss 3.94; node miss 3.82
- 4302 `(\sx+a*?){8,21}(?:(?:x.[ab]*b+))`
  - not_measured; py not_measured 2.03; node not_measured 1.99
- 4473 `x|\s(?:$-+-*)`
  - not_measured; py not_measured 1.81; node not_measured 1.54
- 6402 `(?:\S+bbb+)|(?:-x-|aaa)`
  - miss; py miss 3.97; node miss 3.88
- 7188 `x.{1,}baa+?!`
  - miss; py miss 4.03; node miss 3.97
- 7593 `[ab]ba(?:-+|-x|bx)|(-ax*-*|.*-aa+)-x*`
  - miss; py miss 4.0; node miss 3.91
- 7702 `(?:a?a+b+[ab]+)`
  - miss; py miss 4.0; node miss 3.84
- 8280 `[a-]b|(?:.*[a-]+)|--?!`
  - miss; py miss 4.04; node miss 3.95
- 9307 `(.{8,39}[ab]*)|a{8,12}!`
  - not_measured; py not_measured 1.14; node not_measured 1.15
- 9318 `(?:(?:b+a|.)b+-{2}|\S*.a{40,40}bb+)`
  - miss; py miss 4.0; node miss 3.83
- 10666 `[a-]?(?!b?.)|(?:[a-]*--*)`
  - miss; py miss 3.86; node miss 3.84
- 10824 `.{40}(?=^x+?b)xa|b?(?:\S*b*(a)*?)`
  - not_measured; py not_measured 1.35; node not_measured 1.17
- 11078 `(?:-a*?)|a+x+?a?x|.+axx*x`
  - miss; py miss 3.93; node miss 3.84
- 11261 `(?:((x+-)*?)x+)|-{3,35}$!`
  - not_measured; py not_measured 1.9; node not_measured 2.07
- 11469 `(x{3,}-*-|$)(?!a-|x+)!`
  - miss; py miss 3.99; node miss 3.93
- 12098 `b[a-](?:(?:(x+|-+)x+))`
  - not_measured; py not_measured 1.7; node not_measured 2.68
- 12443 `(?:x*x*)|a?(?!xb)`
  - not_measured; py not_measured 1.35; node not_measured 1.47
- 13392 `(?:(?:[^a]bx-)+)b*a{8,39}x!`
  - miss; py miss 4.02; node miss 3.93
- 13524 `x+b(x|b|a)+|-+x(?:x|b)b|(?:\S*x?b+)`
  - miss; py miss 3.95; node miss 3.93
- 13556 `(?:a??|a)a?|(?:(ax)+a*?)|[^a]+[a-]*`
  - not_measured; py not_measured 1.06; node not_measured 0.98
- 14078 `b?a{8,28}(?:[ab]*a)|(aa+|\S+-a--)(x*)-+!`
  - miss; py miss 3.92; node miss 3.83
- 14395 `(?:a.{40,}[a-]x)-+-|^(?=[^a]*|[ab]*)-?-$`
  - miss; py miss 3.95; node miss 3.98
- 14514 `(?:(\s+(x)bx*)x*)|b+-*?!`
  - miss; py miss 3.89; node miss 3.87
- 14590 `x?\s+(?:(?:$(a?)?x|a{2,}b?|b{0,}?)b*?)`
  - not_measured; py not_measured 1.59; node not_measured 2.23
- 14658 `(?:[^a]+b*)|[^a]{8,12}?|-+-{40,40}!`
  - not_measured; py not_measured 1.9; node not_measured 1.55
- 14661 `\s-\s-*b*|(?:x*x*?)`
  - not_measured; py not_measured 1.21; node not_measured 1.24
- 15930 `x.b{8,}\S?|(?:.{32,40}(?:-x)+)`
  - not_measured; py not_measured 1.86; node not_measured 1.99
- 15992 `(?:(?:-bx+|x-b*)(b)b+)`
  - not_measured; py not_measured 2.08; node not_measured 1.31
- 16214 `[ab]*?(?!ba{16}b+bx)b??-+?-!`
  - miss; py miss 3.95; node miss 4.1
- 16219 `(?:x+?xx+)`
  - not_measured; py not_measured 1.15; node not_measured 1.56
- 18255 `(?:x|-)x|a{4}xb+-|(?:a+a*)`
  - not_measured; py not_measured 1.8; node not_measured 1.16
- 18770 `x{16,}(a(?:b)*(b+a-)?)`
  - miss; py miss 3.98; node miss 3.83
- 19166 `[ab]{1}\s{40}ax|(?:\S*x*[ab]??)`
  - not_measured; py not_measured 1.2; node not_measured 2.08
- 19852 `(.+ax?|(?:x)|(?:b))-*a`
  - meets; py miss 4.0; node meets 6.02
- 20283 `ba(?:((-|-)a-|[^a]+-)x+)a-`
  - not_measured; py not_measured 2.09; node not_measured 8.87
- 20463 `b(?:(?:[ab](.+)?--)[ab]??\S(a*)?)-$`
  - miss; py miss 3.98; node miss 3.84
- 21113 `(?:a*(?:a+))`
  - not_measured; py not_measured 1.1; node not_measured 1.31
- 21152 `(?=b+$x{16,26}?)a|(?:x{1,40}(x*)??)`
  - miss; py miss 3.96; node not_measured 2.62
- 21371 `(a+-*-+?)a?|a+-{16,32}b|a?`
  - not_measured; py not_measured 1.83; node not_measured 1.25
- 21418 `(x*?|b??a*b|x)[a-]*?!`
  - miss; py miss 4.01; node miss 3.88
- 21699 `x(?:.*ab-)|(b-*?-*)x*|(-x|xx)+xa`
  - miss; py miss 3.98; node miss 3.9
- 21701 `((a*|--*)x?a-|(?=b-|-|x?))-*b`
  - miss; py miss 3.96; node miss 3.88
- 23699 `(b*b{3,}?a?)|x{40}[ab]b{1,}!`
  - not_measured; py not_measured 1.72; node not_measured 2.1
- 23751 `a+(?:(a*|b+)a*)|a{1,3}ab.$`
  - not_measured; py not_measured 1.29; node not_measured 1.05
- 24581 `^[a-]*b?b((b)-a)*|((?:a)x|.+?-b)a+x$`
  - miss; py miss 3.96; node miss 4.06
- 24651 `(.*[a-]^\S{1}b+|[a-]?)?(?:a|a|x)`
  - miss; py miss 4.03; node miss 3.89
- 24686 `(a{1,30}|[^a]*a*x-a*)(-+)aa`
  - miss; py miss 4.15; node miss 4.02
- 25340 `^(?!(ax)bb)|b?(?:a*a+)`
  - not_measured; py not_measured 1.07; node not_measured 1.14
- 26432 `^.{1,}|b{1,}\sx*(bbb-x)x+!`
  - not_measured; py not_measured 1.31; node not_measured 1.11
- 26963 `-+(?=x|x)|b(?:\S*x*)`
  - miss; py miss 3.97; node miss 4.01
- 27275 `\S{4,}a-\s{0,}-+?!`
  - miss; py miss 4.05; node miss 3.98
- 27675 `x+($[^a]{32,34}b*)`
  - miss; py miss 3.98; node miss 3.9
- 28463 `(?:$|.*?-b|-?)?a*a`
  - miss; py miss 4.01; node miss 4.13
- 28594 `(?!ab|x+|xb)-*|(?:x*-?x+a??)`
  - not_measured; py not_measured 1.04; node not_measured 1.26
- 28654 `^((.*a{2}b|x{4,7}a)?x)a*x!`
  - not_measured; py not_measured 1.56; node not_measured 1.42
- 28776 `(?:.+-xa-*|[a-])`
  - not_measured; py not_measured 1.5; node not_measured 1.38
- 28795 `ba?x?(?:[ab]?[ab]*(-b|ba)*?)`
  - not_measured; py not_measured 1.32; node not_measured 1.18
- 28868 `(b)+(?:(-|x)*-+)`
  - miss; py miss 3.97; node miss 4.01
- 28892 `.(?:\S+[ab]x--+)(?:ba*-|-ba+|ba?b)-`
  - miss; py miss 3.95; node miss 4.56
- 29035 `^b+aa{0}|(?:a+b*a+)`
  - not_measured; py not_measured 1.78; node not_measured 1.21
- 29265 `a*b?(?:[^a]*\s?[^a]*)`
  - not_measured; py not_measured 0.93; node not_measured 1.18
- 29643 `^[^a]?b(?:b+?b{4,})$`
  - miss; py miss 4.01; node miss 4.0

### Loosened shapes (CHANGELOG `0.3.0`, Task 003-10)

- G1 one repeat is a group or in a group: 29
  - example 3 `(\S*[a-])b+-` (miss)
- G2 rotation: whole set of a group repeat is absorbed by the other repeat: 1
  - example 1873 `[a-]{4,}x(?:x*(?:[^a]?x*b?|\sb?(-)+x))` (miss)
- G3 two open repeats overlap, none in a group: 35
  - example 1205 `[ab]{16,19}|(?:-+[^a]+)|x-+?(?:-)+` (not_measured)
- G4 fewer than two overlapping open repeats: 7
  - example 51 `-*-x?x(?=x-|-*)!` (miss)

## Quiet re-timing of the borderline patterns

Every pattern of steps 1 and 2 with a ratio from 5.0 to 7.0 in some runtime, re-timed after the
load was stopped: `{"patterns": 16, "meets": 16, "miss": 0, "not_measured": 0, "error": 0}`.

- `reject-t3-sec19-gap4-class-bounded-group`: meets; py meets 7.56; node meets 6.85
- `reject-t3-sec19-gap4-dot-star-alternation`: meets; py meets 7.66; node meets 7.1
- `reject-t3-sec19-res9-lookahead-bounded`: meets; py meets 7.12; node meets 6.95
- `reject-t3-sec19-res9-lookahead-alternation`: meets; py meets 7.52; node meets 6.68
- `reject-t3-sec19-d13-alternation-group`: meets; py meets 7.69; node meets 7.0
- `reject-t3-sec19-d13-optional-group`: meets; py meets 7.51; node meets 7.07
- `reject-t3-sec19-d13-optional-trailing-repeat`: meets; py meets 7.69; node meets 6.82
- `reject-t3-sec19-d13-absorbed-before-pair`: meets; py meets 6.73; node meets 7.04
- `reject-t3-sec19-rule9-optional-trailing-bang`: meets; py meets 6.78; node meets 6.8
- `1411`: meets; py meets 7.65; node meets 6.83
- `4930`: meets; py meets 6.53; node meets 7.13
- `10178`: meets; py meets 7.51; node meets 7.07
- `16384`: meets; py meets 7.74; node meets 7.02
- `18238`: meets; py meets 7.68; node meets 7.54
- `25828`: meets; py meets 7.13; node meets 6.39
- `27416`: meets; py meets 7.65; node meets 7.55

The V8 margin over 6 stays thin: the lowest V8 ratio is 6.39.

## Step 4 — AC-4.8, check speed

- Sample, py: base 4528.7 ms, work 5209.2 ms, ratio 1.15 (ceiling 2).
- Sample, node: base 498.6 ms, work 596.3 ms, ratio 1.196 (ceiling 2).

Crafted patterns, best of five fresh processes, work time with the base time in parentheses:

- a? x170, a x172 (512 code points, ceiling 100 ms)
  - Python 8.08 (14.56), V8 3.58 (8.39)
- (.? x150, 62 letters and digits x3, .*) (488 code points, ceiling 100 ms)
  - Python 6.99 (26.66), V8 3.29 (14.23)
- .? x31, (?: x140 a*x x63 )?x (397 code points, ceiling 100 ms)
  - Python 5.15 (3.13), V8 3.44 (1.63)
- 8 nested (.? x12, (?:), a*x x50, )? (383 code points, ceiling 100 ms)
  - Python 7.76 (4.86), V8 4.18 (2.97)
- a? x120, a x120, b* x5 (370 code points, ceiling 100 ms)
  - Python 4.7 (8.0), V8 2.17 (5.18)
- 127 nested capture groups around .*a, each )? (384 code points, ceiling 100 ms)
  - Python 3.9 (2.91), V8 1.44 (1.26)
- 100 nested (a*|b) levels (402 code points, ceiling 100 ms)
  - Python 5.46 (4.89), V8 1.51 (1.4)
- SEC-19 511-code-point pattern (511 code points, ceiling 50 ms)
  - Python 1.77 (1.6), V8 1.36 (1.28)
- W1 (512 code points, ceiling 100 ms)
  - Python 9.26 (4.76), V8 4.89 (2.51)
- W3 (511 code points, ceiling 100 ms)
  - Python 9.33 (8.83), V8 5.06 (4.76)
- W6 (511 code points, ceiling 100 ms)
  - Python 9.39 (4.65), V8 5.26 (2.55)
- W8 (496 code points, ceiling 100 ms)
  - Python 10.41 (4.22), V8 5.31 (2.17)
- W10 (512 code points, ceiling 100 ms)
  - Python 11.4 (4.26), V8 5.34 (2.1)
- review candidate (494 code points, ceiling 100 ms)
  - Python 4.74 (3.24), V8 2.68 (1.76)
- S1 (511 code points, ceiling 100 ms)
  - Python 39.82 (4.07), V8 14.78 (2.18)

All four checks pass in both runtimes. The slowest pattern is S1: 39.82 ms in Python.

Cap vectors of AC-4.3 (verdicts equal in both runtimes):

- CHAIN_CAP 32: `accept-t3-cap-chain-32` accept; 33: `reject-t3-sec1-false-chain-33` reject.
- PATH_CAP 64: `accept-t3-cap-paths-64` accept; 65: `reject-t3-sec1-false-paths-65` reject.
- ABSORBED_CAP 32: `accept-t3-cap-absorbed-32-literals`, `accept-t3-cap-absorbed-32nd-pin`
  accept; 33: `accept-t3-cap-absorbed-33-literals` accept, `reject-t3-guard-absorbed-cap-33rd`
  reject.
- Groups 16: `accept-t3-cap-groups-16` accept; 17: `reject-t3-sec1-false-groups-17` reject.
- WALK_CAP 15: `accept-t3-cap-walk-15` accept; 16: `reject-t3-sec19-walkstop-group` and
  `reject-t3-sec19-walkstop-lookahead` reject; 17: `reject-t3-sec1-false-walk-17th` reject.

## Defects

None. Step 5 changed no file.
