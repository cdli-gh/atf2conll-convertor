import io
import os
import tempfile

from click.testing import CliRunner

from atf2conll_convertor.cli import main
from atf2conll_convertor.convertor import ATFCONLConvertor

HEADER = "# ID\tFORM\tSEGM\tXPOSTAG\tHEAD\tDEPREL\tMISC\n"

ATF_TWO_TEXTS = """\
&P101049 = AnOr 01, 058
#atf: lang sux
@tablet
@obverse
1. 2(disz) ma2 gur
@reverse
1. a-pi4-sal4{ki}-ta
&P222243 = Test
#atf: lang sux
@tablet
@obverse
1. sze-bi gur
"""

CONLL_FIRST = (
    "#new_text=P101049\n" + HEADER
    + "o.1.1\t2(disz)\n"
    + "o.1.2\tma2\n"
    + "o.1.3\tgur\n"
    + "r.1.1\ta-pi4-sal4{ki}-ta\n"
)

CONLL_SECOND = (
    "#new_text=P222243\n" + HEADER
    + "o.1.1\tsze-bi\n"
    + "o.1.2\tgur\n"
)


def test_convert_stream_reads_lines_from_any_iterable():
    c = ATFCONLConvertor()
    c.convert_stream(io.StringIO("&P000001 = Test\n@tablet\n@obverse\n1. lugal e2\n"))
    assert c.tokens == [('o.1.1', 'lugal'), ('o.1.2', 'e2')]


def test_to_string_is_the_conll_of_the_current_text():
    c = ATFCONLConvertor()
    c.convert_stream(io.StringIO(ATF_TWO_TEXTS.split('&P222243')[0]))
    assert c.to_string() == CONLL_FIRST


def test_convert_to_string_returns_every_text_without_writing_files(tmp_path):
    c = ATFCONLConvertor()
    c.outfolder = str(tmp_path)
    assert c.convert_to_string(io.StringIO(ATF_TWO_TEXTS)) == CONLL_FIRST + CONLL_SECOND
    assert list(tmp_path.iterdir()) == []


def test_convert_to_string_of_an_empty_stream_is_empty():
    assert ATFCONLConvertor().convert_to_string(io.StringIO("")) == ""


def test_files_written_by_convert_are_unchanged():
    """convert() + write2file() still write one .conll file per text."""
    with tempfile.TemporaryDirectory() as folder:
        fname = os.path.join(folder, 'texts.atf')
        with open(fname, 'w', encoding='utf-8') as f:
            f.write(ATF_TWO_TEXTS)
        os.makedirs(os.path.join(folder, 'output'))

        c = ATFCONLConvertor(fname, verbose=False)
        c.convert()
        c.write2file()

        for name, expected in (('P101049', CONLL_FIRST), ('P222243', CONLL_SECOND)):
            with open(os.path.join(folder, 'output', name + '.conll'), encoding='utf-8') as f:
                assert f.read() == expected


def test_cli_reads_standard_input_and_writes_standard_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, ['-i', '-'], input=ATF_TWO_TEXTS)
    assert result.exit_code == 0, result.output
    assert result.output == CONLL_FIRST + CONLL_SECOND
    assert list(tmp_path.iterdir()) == []


def test_cli_messages_go_to_standard_error():
    """Warnings must not end up in the CoNLL written to standard output."""
    try:
        runner = CliRunner(mix_stderr=False)
    except TypeError:  # click >= 8.2 always keeps stderr separate
        runner = CliRunner()
    atf = "&P000001 = Test\n@tablet\n@unknownsurface\n@obverse\n1. lugal\n"
    result = runner.invoke(main, ['-i', '-', '-v'], input=atf)
    assert result.exit_code == 0
    assert result.stdout == "#new_text=P000001\n" + HEADER + "o.1.1\tlugal\n"
    assert 'Unrecognized @' in result.stderr
