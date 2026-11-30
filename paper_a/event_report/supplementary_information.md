# Supplementary information

**Article:** Privacy-Preserving Report-Bound Spatiotemporal Verification for Vehicular Crowdsensing  
**Journal:** Telecommunication Systems  
**Authors:** Lili He, Sheng Jiang, Shuang Chen, Lei Zhang  
**Affiliation:** College of Information and Electronic Technology, Jiamusi University, Jiamusi 154007, China  
**Corresponding author:** Lei Zhang, 8213662@163.com

The `prototype/` directory contains the software prototype and tests. The `experiments/` directory contains the recorded results and reproduction commands. The four-arm comparison includes hidden-context Groth16, BBS+ selective disclosure, a P-384 privately verifiable token flow based on RFC 9578, and a trusted-issuer control. The BBS+ arm verifies disclosed event coordinates and a digest of the submitted plaintext. The token arm verifies a token at the issuer in a separate redemption call. Its event coordinates and report digest are independent redemption metadata. The timing and byte boundaries of these research implementations are documented in `experiments/README.md`.

The synthetic residual-channel run uses `experiments/residual_channel.py`. The recorded settings, seed-level outcomes, and aggregates are in `experiments/residual_channel.json` and `experiments/residual_channel.log`. Figure 14 reports candidate counts and nearest-time matching for the simulated arrival and delay distributions.
