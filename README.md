# PathToFluent Beeline

Turn an episode you have already watched into a shorter audio file with only the speech in it, cut by its subtitle timings and tagged for Apple Music.

Part of the [PathToFluent](https://github.com/pathtofluent) tools. It works on its own.

## Status

Being built. [SPEC.md](SPEC.md) says what it will do. So far (0.1.0) there is the logic and its tests, and no page: nothing cuts audio yet.

You can see what Beeline would keep from an episode by pointing it at the subtitle file:

```
python3 beeline.py --check "Show Name_S01E02_Title.srt" --language es
```

It reports how many lines count as speech, how long the condensed audio would be, and the name and tags the file would get. It needs Python 3 and nothing else.

## Tests

```
python3 tests/test_spans.py
python3 tests/test_lines.py
python3 tests/test_names.py
python3 tests/test_subs.py
```

## Credit

The idea comes from [Condenser](https://ercanserteli.com/condenser) by Ercan Serteli. Beeline's code is its own.

## Licence

AGPL-3.0 or later. See [LICENSE](LICENSE).
