# Third-party notices

- `y-wi/multisim-native-mcp` v0.5.4 runs in its own MCP subprocess. The gateway's Native worker extends it with interactive switch and indicator tools. MIT, copyright (c) 2026 y-wi. [Upstream license](https://github.com/y-wi/multisim-native-mcp/blob/v0.5.4/LICENSE)
- `yxy050208/multisim-mcp` v1.3.1 runs in its own MCP subprocess. The gateway's COM worker exposes its existing synchronized transient measurement method. MIT, copyright (c) 2026 Multisim MCP contributors. [Upstream license](https://github.com/yxy050208/multisim-mcp/blob/v1.3.1/LICENSE)
- The COM backend optionally uses `electronics-workbench-decoder` v0.2.0 under ISC for `.ms14` XML conversion. [COM backend notices](https://github.com/yxy050208/multisim-mcp/blob/v1.3.1/THIRD_PARTY_NOTICES.md)
- The gateway depends on the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) under MIT.
- NI Multisim is separate software. Users install and license it independently. Multisim component databases, NI program files, extracted models and circuit templates are excluded from this repository.

The native backend uses Frida and non-public Multisim interfaces. Review the license and any additional terms applicable to your NI installation before using or distributing an integration that depends on those interfaces. Section 1.B of the [NI General Purpose Software License Agreement](https://www.ni.com/en/about-ni/legal/software-license-agreement.html/) addresses reverse engineering and discovery of non-public interfaces. NI documents where to find [additional installed license terms](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z0000019X3KSAU).

### Offline project tools
The ASCII path, MS14 operations, placement and beautifier modules are adapted from haoyu8717-ship-it/multisim-mcp commit b419f0f under the following MIT license.

MIT License

Copyright (c) 2026 Multisim MCP contributors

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
