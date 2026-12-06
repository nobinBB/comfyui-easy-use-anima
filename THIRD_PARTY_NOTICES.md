# Third-party notices

## ComfyUI Impact Pack

- Source: https://github.com/ltdrdata/ComfyUI-Impact-Pack
- Authors: ltdrdata and upstream contributors.
- License: GNU General Public License version 3.
- Baseline: locally installed Impact Pack 8.30 `modules/impact/wildcards.py`.

`_vendor_impact/engine.py` contains mechanically extracted, unchanged syntax
functions, with standalone dictionary access supplied by easy-use-anima.
The ALL-Full loader adds its own component/LoRA caching, file discovery,
negative-block routing, conditioning and pipe integration. It does not import
or register Impact Pack. Source SHA-256, date and adaptations are recorded in
`_vendor_impact/NOTICE`; its complete upstream license is preserved in
`_vendor_impact/LICENSE`. The combined project remains GPL-3.0-only.

## ComfyUI Prompt Control

- Source: https://github.com/asagi4/comfyui-prompt-control
- License: GNU General Public License v3.0 (not MIT)
- Upstream authors: asagi4 and contributors, as identified by the upstream project.
- Baseline: locally installed source reporting version 2.1.2; vendored/adapted 2026-12-04.

`_vendor_prompt_control` contains a private parser/utility/LoRA scheduler subset
used by `PC: Schedule LoRAs Plus`. Prompt Control's separate extension is no
longer required. The parser and LoRA graph-building behavior are retained;
unrelated prompt-encoding nodes and node registrations are not included.
Source file hashes and modification details are in `_vendor_prompt_control/NOTICE`.
The upstream GPL license is preserved verbatim in `_vendor_prompt_control/LICENSE`.
The combined project remains GPL-3.0-only. See `LICENSE`.

## ComfyUI-Easy-Use

- Source: https://github.com/yolain/ComfyUI-Easy-Use
- License: GNU General Public License v3.0

The Easy-Use pipeline structure, loader design, resolution configuration, and full sampler integration are used as the basis of this extension. The combined project is distributed under GPL-3.0-only. See `LICENSE`.

## ComfyUI Prompt Reader Node / SD Prompt Saver

- Source: https://github.com/receyuki/comfyui-prompt-reader-node
- License: MIT
- Copyright: Copyright (c) 2023 Rhys Yang

The behavior of `Anima Prompt Saver` is adapted from the `SD Prompt Saver` node.

MIT License

Copyright (c) 2023 Rhys Yang

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
