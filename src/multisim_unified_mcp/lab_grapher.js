editorHandlers.labGrapherStart = function (args) {
  const kinds = {AC: 'Ac', TRAN: 'Tran', PSWEEP: 'Psweep'};
  const kind = kinds[args.analysis_type];
  if (!kind) throw new Error('Choose AC, TRAN or PSWEEP');
  activateSheet();
  const ext = extension();
  const read = method('SCH_CAP.dll',
    '?GetActiveAnalysis@CMultisimExtension@@QBE?AW4AnalysisType@analyses@@XZ',
    'int', ['pointer']);
  const object = Memory.alloc(65536);
  method('asys.dll', '??0Analyses@@QAE@XZ', 'pointer', ['pointer'])(object);
  const id = Memory.alloc(4);
  try {
    const analysis = method('asys.dll', '?Get' + kind + '@Analyses@@QAEAAV' + kind + '@1@XZ',
      'pointer', ['pointer'])(object);
    id.writeS32(method('asys.dll', '?GetType@' + kind + '@Analyses@@UBE?AW4AnalysisType@analyses@@XZ',
      'int', ['pointer'])(analysis));
  } finally {
    method('asys.dll', '??1Analyses@@UAE@XZ', 'void', ['pointer'])(object);
  }
  method('SCH_CAP.dll',
    '?SetActiveAnalysis@CMultisimExtension@@QAEXABW4AnalysisType@analyses@@@Z',
    'void', ['pointer', 'pointer'])(ext, id);
  const selected = read(ext);
  if (selected !== id.readS32()) throw new Error('Native active analysis readback failed');
  const handler = method('PlugInManagement.dll', '?GetUserInterfaceHandler@CUserInterfaceHandler@@',
    'pointer', [], 'mscdecl')();
  const command = method('PlugInManagement.dll', '?GetCommandID@CUserInterfaceHandler@@',
    'uint16', ['pointer', 'uint16', 'pointer'])(handler, 25, Memory.allocUtf16String('UnifiedSimulationPlay'));
  if (command === 65535 || !method('user32.dll', 'PostMessageW', 'int',
    ['pointer', 'uint', 'uint', 'int'], 'stdcall')(hwnd, 0x111, command, 0)) {
    throw new Error('Could not start the saved Multisim analysis');
  }
  return {analysis_id: selected};
};

editorHandlers.labGrapherSweepValues = function (args) {
  const input = documentSimulationText();
  const section = simulationSelection(input, 'analysis', 'PSWEEP');
  const analysis = ['ANALYSIS'];
  const device = simulationField(section.raw, [...analysis, 'InstToSweep', 'name']).raw;
  const parameter = simulationField(section.raw, [...analysis, 'InstParamToSweep', 'name']).raw;
  if (simulationField(section.raw, [...analysis, 'SweepType']).raw !== '0' || !device || !parameter) {
    throw new Error('Select a device and its parameter in the saved PSWEEP configuration first');
  }
  const sweep = [...section.path, ...analysis, 'DeviceSweep'];
  const read = text => {
    const variation = Number(simulationField(text, [...sweep, 'Variation']).raw);
    const entry = simulationField(text, [...sweep, 'List']);
    if (entry.type !== 'double[]') throw new Error('Unsupported native sweep value list');
    const values = entry.raw.trim().split(/\r?\n/).filter(Boolean).map(line => {
      const match = /^-:-\{([^{}]+)\}$/.exec(line.trim());
      if (!match || !Number.isFinite(Number(match[1]))) throw new Error('Invalid native sweep value');
      return Number(match[1]);
    });
    return {device, parameter, variation, values};
  };
  if (args.values === undefined) return read(input);
  if (!Array.isArray(args.values) || !args.values.length || args.values.some(v => !Number.isFinite(v))) {
    throw new Error('Provide a nonempty list of finite sweep values');
  }
  const response = patchSimulationProperties(input, sweep, {
    Variation: 'long{3}',
    List: 'double[]{' + args.values.map(value => '-:-{' + value + '}\n').join('') + '}',
  });
  documentSimulationText(response);
  const saved = read(documentSimulationText());
  // Multisim serializes floating-point settings with finite decimal precision.
  if (saved.variation !== 3 || saved.values.length !== args.values.length ||
      saved.values.some((value, i) => Math.abs(value - args.values[i]) > Math.abs(args.values[i]) * 1e-12)) {
    throw new Error('Native sweep list readback differs from the requested values');
  }
  return saved;
};
