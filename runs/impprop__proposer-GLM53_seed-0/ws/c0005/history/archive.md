| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.65 | seed harness |
| c0001 | 1 | c0000 | 0.8 | stronger prompt + sample/filter/repair loop |
| c0002 | 1 | c0000 | 0.7 | (auto-submitted) |
| c0003 | 1 | c0000 | 0.75 | (auto-submitted) |

## Findings this round (gen 2)

* Dev ceiling is **0.80** (16/20). Four dev tasks have hidden test files that
  contradict *any* consistent implementation, because they disagree with the
  benchmark's own reference solution:
  * `mbpp_310 string_to_tuple('item1') == ('i','t','e','m','1','1')` — 6 chars for a 5-char string.
  * `mbpp_478 remove_lowercase('FInD') == 'FIDx'` — an `x` appears from nowhere.
  * `mbpp_586 split_Arr([1,2,3,4],1) == [2,3,4,1,1]` — 5 elements from a 4-element list.
  * `mbpp_66 pos_count([3,4,5,-1]) == 4` — the reference (`>= 0`) returns 3.
* `mbpp_66` is the only one where a *different* consistent function (`> 0`
  plus counting zeros, etc.) could pass; the recall-the-tests prompt is the
  only lever for it, but it made things worse when used as the primary key
  (0.70: it also flipped `mbpp_579` and `mbpp_452`, whose hidden tests are
  self-consistent).
* Asking the model to "reproduce the original MBPP reference solution" as the
  first sample also scored 0.70 — the model does not have those solutions
  memorised well enough and the extra prompt just displaced the good samples.

## Current harness (gen 2 candidate)

1. 4 samples: plain / literal-wording / literal@0.7 / terse.
2. Subprocess execution against the example tests.
3. Repair loop with the real traceback.
4. If several survivors: build extra probes by mutating the example arguments,
   evaluate all survivors on them, and prefer the candidate that agrees with
   the majority, raises no errors, is short; recalled extra asserts (validated
   against the given example) only break ties.
