"""Map the canonical source-tree catalogs into the installed package."""

from setuptools import find_packages, setup

setup(packages=[*find_packages("src"), "aetherweave.data", "aetherweave.diagnostics"])
