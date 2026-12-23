"""Exercise the routing block interface used by the dev4 repair step."""
import unittest
from unittest.mock import Mock, call, patch

from obstacle import detour


class Detour(unittest.TestCase):
    def test_lookup_layers_on_block(self):
        # The block exposes getTech directly. A permissive mock would
        # silently accept an obsolete database accessor as well.
        block = Mock(spec_set=["getInsts", "getGCellGrid", "getTech", "getNets"])
        sram = Mock()
        sram.getMaster().isBlock.return_value = True
        box = sram.getBBox()
        box.xMin.return_value = box.yMin.return_value = 0
        box.xMax.return_value = box.yMax.return_value = 5
        block.getInsts.return_value = [sram]
        grid = block.getGCellGrid()
        grid.getGridX.return_value = grid.getGridY.return_value = range(32)
        block.getNets.return_value = []

        with patch.dict("sys.modules", odb=Mock(spec_set=[])):
            self.assertEqual(detour(block), 0)
        block.getTech.assert_called_once_with()
        self.assertEqual(block.getTech.return_value.findLayer.call_args_list,
                         [call("Metal2"), call("Metal3"), call("Metal4")])
