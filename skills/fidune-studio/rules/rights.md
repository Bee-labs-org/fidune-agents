# Rights and licences

Everything in a package, an experience, a Space or a hosted bundle must be the creator's own or licensed to them.
Ask the creator; never assume. Write what you were told in `license.notes`.

- **`license`**: `{code, content, notes?}`: `code` covers any code (a hosted bundle's scripts), `content` covers text,
  images and sounds, as SPDX ids where one fits (`Apache-2.0`, `MIT`, `CC-BY-4.0`, `CC0-1.0`), or the creator's own words
  ("All rights reserved"). The starters are Apache-2.0 / CC-BY-4.0 starter text: replace it.
- **Third-party files in a hosted bundle** (fonts, images, sounds, a small library): only with a licence that allows
  redistribution in an app (SIL OFL fonts, CC0 or CC BY images and sounds, MIT/BSD/Apache code). Keep the licence
  text in the bundle as a `.txt` file (for example `licenses.txt`) and credit CC BY authors on screen or in that
  file. No ripped game assets, no music the creator does not hold the rights to, no trademarks or characters of
  other games, films or brands.
- **Fidune media** (`provider: fidune`, a file the creator uploaded): `rights {owner, licence: own | cc-by |
  cc-by-sa | cc0 | licensed, release_ref?}` is required (`SNX-05.rights`); a real person's face or voice needs
  `likeness: true` and `rights.release_ref`, the reference of their signed release (`SAG-11.release`).
- **YouTube and TikTok media** are shown in the provider's own player, under the provider's terms: only the
  creator's own videos or ones they may feature; no `rights` field there (`SPC-13.media`).
- **Assistant output**: code and text you write for the creator become theirs to licence, but you must not copy
  substantial parts of someone else's game, course or book into the draft.
- **Never** credentials, API keys or secrets in any file (`SPC-08.secret`); never an endorsement, review or
  qualification the creator does not have.
