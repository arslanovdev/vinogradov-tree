"""Classification of GEDCOM @S@ records for the artifact register.

Each entry: kind, originality, directness, repository.
  kind        — short source type label;
  originality — original | image-of-original | official-extract | index |
                transcription | derivative-publication | user-tree |
                manuscript-compilation | photo-of-object | photo-portrait |
                reference | oral;
  directness  — direct (record names the person in the role) | indirect |
                context (background, not about the person) | lead (hint only).
"""

from __future__ import annotations

S = {}


def add(ids, kind, originality, directness, repo=""):
    for sid in ids.split():
        S[sid] = dict(kind=kind, originality=originality, directness=directness, repository=repo)


NARB = "НА РБ (Национальный архив Республики Башкортостан)"
CAMO = "ЦАМО РФ (через pamyat-naroda.ru / obd-memorial.ru / podvignaroda.ru)"

add("S1 S2 S3 S5 S6", "ревизская сказка", "image-of-original", "direct", NARB)
add("S4", "решение о причислении переселенцев", "image-of-original", "direct", NARB)
add("S18", "ревизская сказка", "transcription", "direct", "ЦГА Республики Мордовия")
add("S79", "ревизская сказка", "image-of-original", "direct", "архив не указан (фото из личного архива)")
add("S7 S8", "метрическая книга", "index", "direct", NARB)
add("S9 S10 S11 S13 S66", "метрическая книга", "image-of-original", "direct", NARB)
add("S40 S41 S42 S43", "метрическая книга", "index", "direct", NARB)
add("S12 S24 S25 S72", "метрическая книга", "index", "direct", NARB)
add("S14 S15 S16 S17 S37", "перепись (подворная/поселенная)", "image-of-original", "direct", NARB)
add("S38 S39", "дело крестьянского землевладения", "image-of-original", "indirect", NARB)
add("S19", "книга учёта населения", "image-of-original", "indirect", "ОГАОО (Оренбургская обл.)")
add("S20", "соглашение о переселении", "transcription", "direct", NARB)
add("S21", "рукописная родословная (краеведческая)", "manuscript-compilation", "indirect", "частное собрание (А. М. Бекин)")
add("S22 S23", "печатный список (книга памяти)", "derivative-publication", "direct", "издательство «Китап»")
add("S26 S27 S29 S52 S53 S55 S56 S63 S70 S76 S77 S82 S87 S92 S93 S95", "публикация", "derivative-publication", "context")
add("S28 S36", "рабочий справочник исследователей", "index", "lead", "сообщество (Telegram)")
add("S30", "кладбищенская картотека", "official-extract", "direct", "МБСУ «Ритуал», г. Салават")
add("S31 S34 S35", "военный документ (онлайн-банк)", "image-of-original", "direct", CAMO)
add("S32 S80 S81", "пользовательское древо", "user-tree", "lead", "familio.org")
add("S33", "индекс ревизских сказок", "index", "direct", "familio.org (каталог)")
add("S44 S45 S50 S67 S73", "семейный фотоархив", "photo-portrait", "indirect", "семейный архив")
add("S57 S65 S74 S88 S89", "фотография надгробия", "photo-of-object", "direct", "кладбище с. Фёдоровка")
add("S46 S47 S60 S61 S62 S64", "боевой документ / справка о части", "derivative-publication", "context")
add("S48 S49 S90 S91", "географическая справка", "reference", "context")
add("S51 S54 S58 S75 S78 S83", "архивное дело (фон)", "transcription", "context", NARB)
add("S59 S69", "книга памяти жертв репрессий", "derivative-publication", "direct")
add("S68", "ведомость справок о судимости", "image-of-original", "direct", "РГБ")
add("S71 S94", "газета", "derivative-publication", "context", "газета «К победе»")
add("S84 S85 S86", "список потерь ПМВ", "image-of-original", "direct", "РГВИА / РГБ")

ORAL = dict(
    kind="устные сведения семьи",
    originality="oral",
    directness="direct",
    repository="владелец дерева и родственники",
)
MEDIA = dict(kind="локальный скан/фото", originality="image-of-original", directness="direct", repository="public/photos")
