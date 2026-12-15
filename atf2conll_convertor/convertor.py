import unicodedata
import codecs
import click
import os
import re

OUTPUT_FOLDER = 'output'

# An inline structure description, e.g. "1. ($ blank space $) 2(disz) lugal".
# The words inside describe the surface, they are not signs. ATF writes the
# markers both spaced and unspaced: "($blank space$)", "($blank$)".
INLINE_STRUCTURE = re.compile(r'\(\$.*?\$\)')


def is_number(s):
    try:
        float(s)
        return True
    except ValueError:
        pass

    try:
        unicodedata.numeric(s)
        return True
    except (TypeError, ValueError):
        pass

    return False


class ATFCONLConvertor:
    def __init__(self, inputFile=None, verbose=False):
        """
        :param inputFile: the ATF file read by convert(). It can be left out
            when the ATF comes from convert_stream() or convert_to_string().
        """
        self.inputFileName = inputFile if inputFile is not None else '<stream>'
        self.outfolder = os.path.join(os.path.dirname(inputFile or ''), OUTPUT_FOLDER)
        self.verbose = verbose
        # Collects the CoNLL of finished texts in convert_to_string(), instead
        # of writing them to files.
        self.__collected = None
        self.__reset__()

    def __reset__(self):
        self.outputFilename = ''
        self.surfaceMode = ''
        self.inEnvelope = ''
        self.column = ''
        self.tokens = []

    def convert(self):
        if self.verbose:
            click.echo('Info: Reading file {0}.'.format(self.inputFileName), err=True)
        with codecs.open(self.inputFileName, 'r', 'utf-8') as openedFile:
            self.convert_stream(openedFile)

    def convert_stream(self, stream, name=None):
        """Parse ATF from ``stream``, any iterable of lines (an open file, ``sys.stdin``, ``io.StringIO``).

        As with convert(), each text is finished when the next one starts, and
        the last one is left in ``self.tokens`` for write2file() or to_string().

        :param name: what to call the input in messages, e.g. ``<stdin>``.
        """
        if name is not None:
            self.inputFileName = name
        for (i, line) in enumerate(stream):
            self.__parse(i, line.strip())

    def convert_to_string(self, stream, name=None):
        """Convert all the texts in ``stream`` and return their CoNLL as one string.

        Nothing is written to files.
        """
        self.__collected = []
        try:
            self.convert_stream(stream, name)
            if len(self.tokens) > 0:
                self.__collected.append(self.to_string())
            return ''.join(self.__collected)
        finally:
            self.__collected = None

    def to_string(self):
        """The CoNLL for the current text, as write2file() writes it."""
        self.__check_unique_ids()
        lines = ["#new_text=" + self.outputFilename + "\n",
                 "# ID\tFORM\tSEGM\tXPOSTAG\tHEAD\tDEPREL\tMISC\n"]
        lines.extend(tok[0] + '\t' + tok[1] + '\n' for tok in self.tokens)
        return ''.join(lines)

    def write2file(self):
        outfile_name = os.path.join(self.outfolder, self.outputFilename + ".conll")
        with codecs.open(outfile_name, 'w+', 'utf-8') as outputFile:
            outputFile.write(self.to_string())

    def __check_unique_ids(self):
        IDlist = list(map(lambda x: x[0], self.tokens))
        if len(IDlist) != len(set(IDlist)):
            click.echo(
                'Error: File {0}, Text {1} : IDs generated are not unique'.format(self.inputFileName,
                                                                                  self.outputFilename),
                err=True)

    def __finish_text(self):
        if self.__collected is not None:
            self.__collected.append(self.to_string())
        else:
            self.write2file()

    def __clean(self, tokenList):
        """Drop the words of an inline ($ ... $) structure description.

        Spans closed on their own line are removed before tokenising, so what
        reaches here is a span left open at the end of a line.
        """
        outTokenlist = []
        insert = True
        for tok in tokenList:
            if tok == u'($':
                insert = False
            elif tok == u'$)':
                insert = True
            elif insert:
                outTokenlist.append(tok)
            else:
                pass
        return outTokenlist

    def __parse(self, linenumber, line):
        line = INLINE_STRUCTURE.sub(' ', line)
        tokenizedLine = line.split(" ")
        if len(line) == 0:
            pass
        elif line[0] == "&":
            if len(self.tokens) > 0:
                self.__finish_text()
            self.__reset__()
            firstword = tokenizedLine[0].lstrip("&")
            self.outputFilename = firstword
        elif line[0] == "@":
            # @(obverse[\?]?|reverse[\?]?|top[\?]?|bottom[\?]?|left[\?]?|right[\?]?|seal\s([A-Z]{1}|[0-9]+)?|surface [a-zA-Z0-9]+|face [a-zA-Z0-9]+|fragment [a-zA-Z0-9]+)
            firstword = tokenizedLine[0].lstrip("@")
            if firstword == "obverse":
                self.surfaceMode = "o"
            elif firstword == "reverse":
                self.surfaceMode = "r"
            elif firstword == "top":
                self.surfaceMode = "t"
            elif firstword == "bottom" and len(tokenizedLine) == 1:
                self.surfaceMode = "b"
            elif firstword == "bottom":
                self.column = 'b' + tokenizedLine[-1]
            elif firstword == "left":
                self.surfaceMode = "l"
            elif firstword == "right":
                self.surfaceMode = "ri"
            elif firstword == "surface" or firstword == "face":
                self.surfaceMode = tokenizedLine[-1]
            elif firstword == "seal":
                self.surfaceMode = "s" + tokenizedLine[-1]
                self.inEnvelope = ''
            elif firstword == "envelope":
                self.inEnvelope = 'e'
            elif firstword == "column":
                self.column = 'col' + tokenizedLine[-1]
            elif firstword == "fragment":
                self.surfaceMode = "f"
                try:
                    self.column = tokenizedLine[1]
                except IndexError:
                    pass                
            elif firstword == 'tablet' or firstword == 'object':
                if self.verbose:
                    pass
                    # click.echo('File {0}, Linenumber {1} : Found a tablet or object in {2}'.format(self.inputFileName,linenumber, line))
            else:
                if self.verbose:
                    click.echo(
                        'Warning: File {0}, Linenumber {1} : Unrecognized @ in {2}'.format(self.inputFileName,
                                                                                           linenumber, line),
                        err=True)
        elif line[0] != "#" and is_number(line[0]):
            linenumber = tokenizedLine[0].rstrip(".")
            # a removed structure description leaves an empty token behind
            tokensToProcess = [token for token in tokenizedLine[1:] if token]
            cleanTokensToProcess = self.__clean(tokensToProcess)
            for i in range(len(cleanTokensToProcess)):
                prefix = self.inEnvelope + self.surfaceMode
                if self.column == '':
                    IDlist = [prefix, linenumber, str(i + 1)]
                else:
                    IDlist = [prefix, self.column, linenumber, str(i + 1)]
                ID = ".".join(IDlist)
                form = cleanTokensToProcess[i]
                form_clean = form.replace('#', '').replace('[', '').replace(']', '').replace('<', '').replace('>',
                                                                                                              '').replace(
                    '!', '').replace('?', '').replace('_', '')
                if not form_clean:
                    continue
                self.tokens.append((ID, form_clean))
