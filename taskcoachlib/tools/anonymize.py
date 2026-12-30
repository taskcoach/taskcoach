"""
Task Coach - Your friendly task manager
Copyright (C) 2011 Task Coach developers <developers@taskcoach.org>

Task Coach is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Task Coach is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""

import os

from taskcoachlib.persistence.xml.reader import parse
from taskcoachlib.persistence.xml.writer import PIElementTree


def anonymize(filename):
    """Anonymize the file specified by the filename by reading its
    contents, replacing the contents with X's and saving the anonymized
    contents to a copy of the file."""

    def anonymize_string(string):
        """Return an anonymized version of the string."""
        return "X" * len(string)

    def anonymize_text(text):
        """Return an anonymized version of the text, keeping the line
        breaks."""
        return "\n".join([anonymize_string(line) for line in text.split("\n")])

    def anonymize_node(node):
        """Recursively anonymize the node and all of its child nodes."""
        for child in node:
            anonymize_node(child)

        if "subject" in node.attrib:
            node.attrib["subject"] = anonymize_string(node.attrib["subject"])

        if node.tag in ("description", "data") and node.text:
            node.text = anonymize_text(node.text)
            if node.tag == "data":
                node.attrib["extension"] = anonymize_string(
                    node.attrib["extension"]
                )

        if (
            node.tag == "property"
            and "name" in node.attrib
            and node.attrib["name"] == "username"
        ):
            node.text = "XXX"

        if node.tag == "attachment" and "location" in node.attrib:
            node.attrib["location"] = anonymize_string(node.attrib["location"])
        for sender in ("fromName", "fromAddress"):
            if sender in node.attrib:
                node.attrib[sender] = anonymize_string(node.attrib[sender])
        node.attrib.pop("sentDateTime", None)

    with open(filename, encoding="utf-8") as file:
        root, versions = parse(file.read())
    anonymize_node(root)
    name, ext = os.path.splitext(filename)
    anonymized_filename = name + ".anonymized" + ext
    # With the version line, without which Task Coach refuses the file
    with open(anonymized_filename, "wb") as file:
        PIElementTree(
            "\n".join("<?%s?>" % text for text in versions), root
        ).write(file, "utf-8")
    return anonymized_filename
