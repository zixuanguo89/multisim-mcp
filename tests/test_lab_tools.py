from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from multisim_unified_mcp.lab_analysis import bandwidth, edge_time, parameter_readback, response_vectors
from multisim_unified_mcp.lab_instruments import configure_instrument, list_instruments


class LabAnalysisTest(unittest.TestCase):
    def test_expression_readback_preserves_original_slot(self):
        record = {"index": 1, "expression": "4.7k", "value": 3980, "unit": "Ohm"}
        result = parameter_readback({"parameters": [record]})["parameters"][0]
        self.assertEqual(result["value"], 4700)
        self.assertEqual(result["stored_value"], 3980)
        self.assertEqual(record["value"], 3980)
        self.assertEqual(parameter_readback({**record, "expression": "2*R"})["value_source"],
                         "unresolved_expression")

    def test_cutoff_interpolation_and_open_sweep_edges(self):
        result = bandwidth([100, 1000, 10000], [-6, 0, -6])
        self.assertAlmostEqual(result["lower_cutoff_hz"], 100 ** 0.5 * 1000 ** 0.5)
        self.assertAlmostEqual(result["upper_cutoff_hz"], 1000 ** 0.5 * 10000 ** 0.5)
        one_sided = bandwidth([100, 1000, 10000], [0, -2, -6])
        self.assertIsNone(one_sided["lower_cutoff_hz"])
        self.assertIsNone(one_sided["bandwidth_hz"])
        self.assertIsNotNone(bandwidth([100, 1000], [0, None])["upper_cutoff_hz"])

    def test_ac_ratio_rejects_zero_reference(self):
        with self.assertRaisesRegex(ValueError, "reference signal is zero"):
            response_vectors([100, 1000], [1j, 2j], [0, 1])

    def test_edge_interpolates_both_crossings(self):
        rising = edge_time([0, 1, 2], [0, 0.5, 1], "rise")
        falling = edge_time([0, 1, 2], [2, 1, 0], "fall")
        self.assertAlmostEqual(rising["time_s"], 1.6)
        self.assertAlmostEqual(falling["time_s"], 1.6)
        with self.assertRaisesRegex(ValueError, "does not contain"):
            edge_time([0, 1, 2], [0, 0.2, 0.4], "rise", initial=0, final=1)


class XmlCodec:
    def decode(self, source):
        xml = source + ".xml"
        shutil.copyfile(source, xml)
        return {"xml": xml}

    def encode(self, source, destination):
        shutil.copyfile(source, destination)


class LabInstrumentTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "original.ms14"
        self.output = self.source.with_name("updated.ms14")
        self.codec = XmlCodec()
        self.contents = b"""<Project><InstrumentsData>
<CSourceSymbolCollectNode CompLongName="&amp;ASCXFG1#1/test:">
<InstrumentProperties><CDataElementMap><MapData>
<Element Key="&amp;ASCNI_EWB_WAVE_MODE"><CDataElement Data="0" /></Element>
<Element Key="&amp;ASCNI_EWB_FREQUENCY_VALUE"><CDataElement Data="100" /></Element>
<Element Key="&amp;ASCNI_EWB_SHOW_WINDOW_STATUS"><CDataElement Data="0" /></Element>
</MapData></CDataElementMap></InstrumentProperties>
</CSourceSymbolCollectNode></InstrumentsData></Project>"""
        self.source.write_bytes(self.contents)

    def test_configures_and_rereads_without_touching_source(self):
        result = configure_instrument(self.codec, self.source, self.output, "xfg1",
                                      {"frequency_hz": 2500, "waveform": "square", "show_panel": True})
        self.assertEqual(result["before"]["settings"]["frequency_hz"], 100)
        updated, = list_instruments(self.codec, self.output)["instruments"]
        self.assertEqual(updated["settings"], {"frequency_hz": 2500, "waveform": "square", "show_panel": True})
        self.assertEqual(self.source.read_bytes(), self.contents)

    def test_rejects_invalid_value_and_keeps_existing_output(self):
        with self.assertRaisesRegex(ValueError, "outside its allowed range"):
            configure_instrument(self.codec, self.source, self.output, "XFG1", {"frequency_hz": 0})
        self.assertFalse(self.output.exists())
        with self.assertRaises(FileExistsError):
            configure_instrument(self.codec, self.source, self.source, "XFG1", {"frequency_hz": 2500})
        self.assertEqual(self.source.read_bytes(), self.contents)
