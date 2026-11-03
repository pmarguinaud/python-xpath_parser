from setuptools import setup

setup(
    name='xpath-parser',
    version='0.2.0',
    description='XPath 1.0 parser with a modifiable AST, after Perl XML::XPath::Parser',
    long_description=open('README.md', encoding='utf-8').read(),
    long_description_content_type='text/markdown',
    license='MIT',
    python_requires='>=3.6',
    py_modules=['xpath_parser'],
    extras_require={'dev': ['pytest']},
)
