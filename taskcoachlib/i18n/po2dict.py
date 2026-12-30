#! /usr/bin/env python

"""Generate python dictionaries catalog from textual translation
description.

This program converts a textual Uniforum-style message catalog (.po
file) into a python dictionary

Based on msgfmt.py by Martin v. Löwis <loewis@informatik.hu-berlin.de>

"""

import ast
import re

MESSAGES = {}
STRINGS = set()


def add(id_, string, fuzzy):
    "Add a non-fuzzy translation to the dictionary."
    if not fuzzy and string:
        MESSAGES[id_] = string
    STRINGS.add(id_)


def parse(filename):
    """Parse a .po file and return (dict, encoding) directly without
    writing a file."""
    id = 1
    str = 2
    global MESSAGES
    MESSAGES = {}

    if filename.endswith(".po"):
        infile = filename
    else:
        infile = filename + ".po"

    with open(infile, encoding="utf-8") as f:
        lines = f.readlines()

    section = None
    fuzzy = 0
    msgid = msgstr = ""

    for line in lines:
        if line and line[0] == "#" and section == str:
            add(msgid, msgstr, fuzzy)
            section = None
            fuzzy = 0
        if line[:2] == "#," and "fuzzy" in line:
            fuzzy = 1
        if line and line[0] == "#":
            continue
        if line.startswith("msgid"):
            if section == str:
                add(msgid, msgstr, fuzzy)
            section = id
            line = line[5:]
            msgid = msgstr = ""
        elif line.startswith("msgstr"):
            section = str
            line = line[6:]
        line = line.strip()
        if not line:
            continue
        line = ast.literal_eval(line)
        if section == id:
            msgid += line
        elif section == str:
            msgstr += line

    if section == str:
        add(msgid, msgstr, fuzzy)

    metadata = MESSAGES.get("", "")
    if "" in MESSAGES:
        del MESSAGES[""]

    match = re.search(r"charset=(\S*)\n", metadata)
    encoding = match.group(1) if match else "UTF-8"

    return MESSAGES.copy(), encoding
