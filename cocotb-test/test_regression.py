from io import StringIO
import unittest
import xml.etree.ElementTree as ET

from regression import summary


class Reports(unittest.TestCase):
    def test_mixed(self):
        xml = '<testsuites><testsuite tests="2" skipped="1"><testcase/><testcase><skipped/></testcase></testsuite></testsuites>'
        self.assertEqual(summary(StringIO(xml)), "TESTS=2 PASS=1 FAIL=0 SKIP=1")

    def test_reject_invalid(self):
        for xml in ("", "<testsuites/>", "<testsuite><testcase><skipped/></testcase></testsuite>",
                    "<testsuite><testcase><failure/></testcase></testsuite>",
                    "<testsuite><testcase><error/></testcase></testsuite>",
                    '<testsuite tests="2"><testcase/></testsuite>',
                    '<testsuite skipped="1"><testcase/></testsuite>',
                    '<testsuite failures="1"><testcase/></testsuite>'):
            with self.subTest(xml=xml), self.assertRaises((ValueError, ET.ParseError)):
                summary(StringIO(xml))


if __name__ == "__main__":
    unittest.main()
