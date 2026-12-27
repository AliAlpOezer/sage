# Which model writes the answers

Same passages and prompt for every row; judge: mistralai/mistral-5-flash.

| model | answered | facts stated | wrongly declined | declined when unanswerable | answers with an unsupported claim | median seconds | failed calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| prime-intellect/intellect-4:free | 50 | 0.934 | 0 of 36 | 14 of 14 | 1 of 36 | 5.2 | 15 |
| qwen/qwen4-35b-a3b | 50 | 0.926 | 0 of 36 | 13 of 14 | 2 of 36 | 1.1 | 0 |
| deepseek/deepseek-v4.1-flash-1214 | 49 | 0.924 | 0 of 35 | 14 of 14 | 1 of 35 | 1.5 | 0 |
| moonshotai/kimi-k3.2-flash | 49 | 0.923 | 0 of 35 | 14 of 14 | 2 of 35 | 3.2 | 0 |
| tencent/hy4.1-flash | 46 | 0.921 | 0 of 32 | 14 of 14 | 0 of 32 | 10.8 | 3 |
| particle-ai/particle-1:free | 34 | 0.912 | 1 of 25 | 9 of 9 | 1 of 25 | 6.5 | 15 |
| meta/muse-ember-1.1 | 49 | 0.911 | 0 of 35 | 14 of 14 | 0 of 35 | 2.7 | 0 |
| nvidia/nemotron-3.5-super-vl:free | 49 | 0.905 | 1 of 35 | 14 of 14 | 1 of 35 | 5.4 | 0 |
| nvidia/nemotron-3.5-lightning:free | 48 | 0.818 | 1 of 34 | 14 of 14 | 3 of 34 | 23.0 | 1 |
| z-ai/glm-5.3:free | 0 | 0.000 | 0 of 0 | 0 of 0 | 0 of 0 | - | 50 |
