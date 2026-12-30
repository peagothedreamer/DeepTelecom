# DeepTelecom Studio · third-party notices

Original DeepTelecom code is under MIT (LICENSE). Third-party licenses remain in force.
The Windows build contains Python's runtime license under runtime/LICENSE.txt and
third-party package notices under runtime/Lib/site-packages. The packaged builds
list frontend and font notices in notices.txt. The web build includes the
WebAssembly package notices there as well. The source checkout includes no
preinstalled runtime. Additional notices for pinned Windows runtime components
are provided in studio/release/notices and copied to runtime/notices during packaging.
See registry/rights_manifest.yaml for component hashes and outstanding redistribution review.
These notices do not grant rights to redistribute Microsoft runtime components.

DeepTelecom includes adapted portions of DeepTelecom_Partial under Apache-2.0.
The license is included with the SDK in deeptelecom/weather/LICENSE.Apache-2.0.txt.
Original source and change attribution are retained in the code.

- https://github.com/kygoyuan2004/DeepTelecom_Partial/tree/16cb77e3cf772b16a0c2693f6d54edd31fa3817f
  Multistatic configurations, local simulation, signal processing and sample policies.
- https://github.com/kygoyuan2004/DeepTelecom_Partial/tree/af1c173fb434a759eab0b4e1be703936e9784935
  Waveform and channel handling, MATLAB interoperability, simulation-only
  reservation scoring policy, and format changes.
- https://github.com/kygoyuan2004/DeepTelecom_Partial/tree/d7561a2cc4eb5bfb8e0de136851e8eb9291eeae1
  Weather, motion and spectrum calculation routines integrated with SDK validation.

DeepTelecom's delay profiles use TDL-A through TDL-E and CDL-A through CDL-E of
[Sionna 2.2.1](https://pypi.org/project/sionna/2.2.1/), © 2021–2026 NVIDIA
CORPORATION & AFFILIATES. The JSON tables from
`sionna/phy/channel/tr38901/models/v19_2/` and normalized ray offsets in
`sionna/phy/channel/tr38901/cdl.py` were converted to Python constants.
The original Apache-2.0 terms apply to those parameters. The license text is in
`deeptelecom/weather/LICENSE.Apache-2.0.txt`. An installed Sionna runtime is
separate from these parameters.

No external map, city geometry, proprietary radio runtime, MATLAB installation,
measurement archive, calibration table, field sample, or private project is supplied.
Users must obtain any optional dependencies or data under the applicable terms.
The simulation results have not been validated against physical measurements.
