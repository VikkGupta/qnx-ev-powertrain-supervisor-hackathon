# UDP v2 binary contract

Network byte order, IEEE-754 binary64, no native structure serialization. Observation 252 bytes, advisory 80 bytes. Magic EVG2. Header includes model.json SHA-256, nonzero session and monotonic source ID. v1 remains 148-byte observation + 80-byte advisory and exact-demand lease. v2 enabled explicitly at both endpoints.

| Offset | Bytes | Field |
|---:|---:|---|
|0|4|magic EVG2|
|4|2|version 2|
|6|2|kind 1 observation / 2 advisory|
|8|8|session|
|16|8|observation ID / advisory sequence|
|24|8|observation acquisition monotonic ns / advisory source ID|
|32|32|model SHA-256|
|64|80|observation doubles: demand, vx, wf, wr, SOC, battery temperature, mu, grade, prior front/rear command|
|144|4|measurement quality (0 good, 1 unavailable)|
|148|8|current model time ns|
|156|8|prior diagnostic pre-integration model time ns|
|164|72|actual shaft torque f/r, measured angular velocity f/r, DC power f/r, battery terminal power, current, voltage|
|236|16|current discharge/charge envelope W|

Advisory: offset 64 beta (8), offset 72 status (1: valid, 2: infeasible, 3: unavailable), offsets 73–79 zero. In v2 adapter sequence=source ID, so a restarted HPC process does not reset sequence below ECU high-water mark. Other peers must obey monotonic sequence and source; same-source new sequence is rejected. QNX source/receipt ages both ≤100 ms; eight received packets maximum per batch; current demand must remain same direction and `abs(delta)<=50+0.05*abs(source)` Nm; at ±5 Nm deadband both magnitudes must stay inside and nonzero opposite signs are rejected. Version, session, model hash, reserved bytes and beta bounds checked. Source timestamp is QNX acquisition/publication of the current simulation snapshot; diagnostic model timestamp is earlier (normally 1 ms model difference). No cross-clock wall-time comparison or physical sensor latency validation.

Golden fixture `reference/link_v2_vector.h`, C boundary tests and Python network-order tests. No authentication or cryptographic sender integrity: use a trusted isolated lab link. Model hash identifies model configuration only, not estimator tuning.
