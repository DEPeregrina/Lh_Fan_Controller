import time
import unittest

from fan_widget.system_metrics import SystemMetricsReader


class SystemMetricsTests(unittest.TestCase):
    def test_reads_cpu_memory_and_gpu_identity_without_dependencies(self):
        reader = SystemMetricsReader()
        first = reader.read()
        time.sleep(0.02)
        second = reader.read()
        self.assertIsNotNone(second.cpu_percent)
        self.assertGreaterEqual(second.cpu_percent, 0)
        self.assertLessEqual(second.cpu_percent, 100)
        self.assertIsNotNone(first.memory_total_gib)
        self.assertGreater(first.memory_total_gib, 0)
        self.assertIsInstance(first.gpu_name, str)
        self.assertTrue(first.gpu_name)


if __name__ == "__main__":
    unittest.main()
