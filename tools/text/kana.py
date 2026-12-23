"""Byte table of the game's text: single-byte hiragana 0x99..0xe9 (grid read off the kana palette at ROM 0x781dd5),
ASCII below 0x80, Shift-JIS two-byte kanji/symbols with lead bytes 0x81..0x98."""
HIRA = ('ぁあぃいぅうぇえぉお'           # 99..a2
        'かがきぎくぐけげこご'           # a3..ac
        'さざしじすずせぜそぞ'           # ad..b6
        'ただちぢっつづてでとど'         # b7..c1
        'なにぬねの'                     # c2..c6
        'はばぱひびぴふぶぷへべぺほぼぽ' # c7..d5
        'まみむめも'                     # d6..da
        'ゃやゅゆょよ'                   # db..e0
        'らりるれろゎわをん')          # e1..e9
KANA = {0x99 + i: c for i, c in enumerate(HIRA)}

# Katakana: codes 0x04.. in gojuon order with voiced/small variants, skipping the codes ASCII uses in the same space
# (0x20 space, 0x30..0x39 digits, 0x41..0x5a letters). Read off the katakana palette (ア=05 カ=0e サ=18 タ=23 ナ=2e ハ=3d
# マ=66 ラ=71 ワ=77) and checked on アイテム = 05 07 2a 68.
_KATA = ('ァアィイゥウェエォオ'
         'カガキギクグケゲコゴ'
         'サザシジスズセゼソゾ'
         'タダチヂッツヅテデトド'
         'ナニヌネノ'
         'ハバパヒビピフブプヘベペホボポ'
         'マミムメモ'
         'ャヤュユョヨ'
         'ラリルレロヮワヲン')
_codes = [c for c in range(0x04, 0x80) if c != 0x20 and not 0x30 <= c <= 0x39 and not 0x41 <= c <= 0x5a]
KATA = dict(zip(_codes, _KATA))
