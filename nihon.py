#!/usr/bin/env python3
"""Void Nihon — автономный тренажёр японского для терминала."""
import argparse
import json
import os
import random
import select
import shutil
import time
import sys
import tempfile
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from typing import NamedTuple

VERSION = "4.1.0"
INTERVALS = (0, 1, 3, 7, 14, 30)
COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.name != "nt"


class Card(NamedTuple):
    jp: str
    reading: str
    meaning: str

    @property
    def key(self):
        return self.jp + "|" + self.reading + ("|word" if self.meaning else "|kana")

    def show(self):
        return "  ·  ".join(filter(None, self))


class Lesson(NamedTuple):
    title: str
    hint: str
    cards: list


DATA = """Приветствия|В konnichiwa последний знак は читается wa.
こんにちは|konnichiwa|Здравствуйте
おはよう|ohayou|Доброе утро
こんばんは|konbanwa|Добрый вечер
ありがとう|arigatou|Спасибо
すみません|sumimasen|Извините
またね|mata ne|До встречи

За столом|Ocha — чай. Вежливая приставка o уже входит в слово.
みず|mizu|Вода
おちゃ|ocha|Чай
ごはん|gohan|Варёный рис, еда
さかな|sakana|Рыба
たまご|tamago|Яйцо
りんご|ringo|Яблоко

В кафе|Предмет + o + kudasai — «Дайте ..., пожалуйста». Частица を читается o.
みずをください|mizu o kudasai|Дайте воды, пожалуйста
おちゃをください|ocha o kudasai|Дайте чаю, пожалуйста
ごはんをください|gohan o kudasai|Дайте риса, пожалуйста
これをください|kore o kudasai|Дайте вот это, пожалуйста
いくらですか|ikura desu ka|Сколько стоит?
おいしいです|oishii desu|Вкусно

О себе|Частица は после watashi читается wa и обозначает тему фразы.
はじめまして|hajimemashite|Приятно познакомиться
わたしはがくせいです|watashi wa gakusei desu|Я учащийся
にほんごをべんきょうしています|nihongo o benkyou shite imasu|Изучаю японский
ねこがすきです|neko ga suki desu|Мне нравятся кошки
おなまえはなんですか|onamae wa nan desu ka|Как вас зовут?
よろしくおねがいします|yoroshiku onegaishimasu|Надеюсь, мы поладим

Действия|В этих фразах действие стоит в конце. Окончание masu — вежливая форма.
みずをのみます|mizu o nomimasu|Пью воду
ごはんをたべます|gohan o tabemasu|Ем рис
ほんをよみます|hon o yomimasu|Читаю книгу
おんがくをききます|ongaku o kikimasu|Слушаю музыку
がっこうにいきます|gakkou ni ikimasu|Иду в школу
うちにかえります|uchi ni kaerimasu|Возвращаюсь домой

На уроке|Вопрос часто заканчивается частицей ka. Слово mou здесь значит «ещё».
はい|hai|Да
いいえ|iie|Нет
わかります|wakarimasu|Понимаю
わかりません|wakarimasen|Не понимаю
もういちどおねがいします|mou ichido onegaishimasu|Ещё раз, пожалуйста
だいじょうぶです|daijoubu desu|Всё в порядке

Числа|Для 4, 7 и 9 здесь даны распространённые варианты чтения.
いち|ichi|1
に|ni|2
さん|san|3
よん|yon|4
ご|go|5
ろく|roku|6
なな|nana|7
はち|hachi|8
きゅう|kyuu|9
じゅう|juu|10"""

EXTRA = """В городе|Место + wa doko desu ka — «Где ...?»
えき|eki|Станция
みせ|mise|Магазин
びょういん|byouin|Больница
ゆうびんきょく|yuubinkyoku|Почта
えきはどこですか|eki wa doko desu ka|Где станция?
ここです|koko desu|Вот здесь

Время|В слове kyou долгий звук o. Запиши его как ou или ō.
きょう|kyou|Сегодня
あした|ashita|Завтра
きのう|kinou|Вчера
あさ|asa|Утро
よる|yoru|Ночь
いまなんじですか|ima nanji desu ka|Который сейчас час?

За компьютером|Катаканой часто записывают заимствования. Знак ー удлиняет гласный.
パソコン|pasokon|Персональный компьютер
サーバー|saabaa|Сервер
キーボード|kiiboodo|Клавиатура
マウス|mausu|Мышь
ファイル|fairu|Файл
コード|koodo|Код

Первые кандзи|Запомни чтение именно этого слова. В других словах оно может меняться.
山|yama|Гора
川|kawa|Река
月|tsuki|Луна
空|sora|Небо
花|hana|Цветок
雨|ame|Дождь"""

ROWS = """
あいうえお a i u e o
かきくけこ ka ki ku ke ko
さしすせそ sa shi su se so
たちつてと ta chi tsu te to
なにぬねの na ni nu ne no
はひふへほ ha hi fu he ho
まみむめも ma mi mu me mo
やゆよ ya yu yo
らりるれろ ra ri ru re ro
わをん wa wo n
"""


def vocabulary(text):
    for block in text.split("\n\n"):
        header, *rows = block.splitlines()
        yield Lesson(*header.split("|"), [Card(*s.split("|")) for s in rows])


SOUNDS = """がぎぐげご ga gi gu ge go
ざじずぜぞ za ji zu ze zo
だぢづでど da ji zu de do
ばびぶべぼ ba bi bu be bo
ぱぴぷぺぽ pa pi pu pe po
きゃ きゅ きょ しゃ しゅ しょ|kya kyu kyo sha shu sho
ちゃ ちゅ ちょ にゃ にゅ にょ|cha chu cho nya nyu nyo"""

# One row per lesson. Keep UTF-8 and preserve lesson order for bookmarks.
WORDS = """Семья|かぞく kazoku семья|ちち chichi мой отец|はは haha моя мать|あに ani мой старший брат|あね ane моя старшая сестра
Люди|ひと hito человек|ともだち tomodachi друг|こども kodomo ребёнок|おとな otona взрослый|となりのひと tonari-no-hito сосед
Профессии|せんせい sensei преподаватель|いしゃ isha врач|かいしゃいん kaishain сотрудник фирмы|がくせい gakusei учащийся|てんいん ten-in продавец
Класс|きょうしつ kyoushitsu классная комната|つくえ tsukue письменный стол|いす isu стул|えんぴつ enpitsu карандаш|けしゴム keshigomu ластик
Учёба|しゅくだい shukudai домашнее задание|しけん shiken экзамен|じしょ jisho словарь|じゅぎょう jugyou занятие|しつもん shitsumon вопрос
Дом|いえ ie дом|へや heya комната|だいどころ daidokoro кухня|にわ niwa сад|おふろ ofuro ванна
Вещи|かぎ kagi ключ|かばん kaban сумка|さいふ saifu кошелёк|かさ kasa зонт|とけい tokei часы
Одежда|ふく fuku одежда|くつ kutsu обувь|くつした kutsushita носки|ぼうし boushi головной убор|めがね megane очки
Цвета|あか aka красный|あお ao синий|しろ shiro белый|くろ kuro чёрный|みどり midori зелёный
Животные|いぬ inu собака|ねこ neko кошка|とり tori птица|うさぎ usagi кролик|うま uma лошадь
Тело|あたま atama голова|め me глаз|みみ mimi ухо|て te рука|あし ashi нога
Погода|てんき tenki погода|はれ hare ясная погода|くもり kumori облачность|ゆき yuki снег|かぜ kaze ветер
Сезоны|きせつ kisetsu время года|はる haru весна|なつ natsu лето|あき aki осень|ふゆ fuyu зима
Природа|うみ umi море|もり mori лес|き ki дерево|いけ ike пруд|ほし hoshi звезда
Фрукты|くだもの kudamono фрукты|みかん mikan мандарин|いちご ichigo клубника|バナナ banana банан|ぶどう budou виноград
Овощи|やさい yasai овощи|にんじん ninjin морковь|たまねぎ tamanegi лук|トマト tomato помидор|じゃがいも jagaimo картофель
Напитки|のみもの nomimono напиток|ぎゅうにゅう gyuunyuu молоко|コーヒー koohii кофе|こうちゃ koucha чёрный чай|ジュース juusu сок
Посуда|はし hashi палочки для еды|さら sara тарелка|ちゃわん chawan пиала для риса|コップ koppu стакан|スプーン supuun ложка
Транспорт|でんしゃ densha электричка|じてんしゃ jitensha велосипед|くるま kuruma автомобиль|バス basu автобус|ひこうき hikouki самолёт
Дорога|みち michi дорога|しんごう shingou светофор|こうさてん kousaten перекрёсток|きっぷ kippu билет|ちず chizu карта
Направления|みぎ migi направо|ひだり hidari налево|まっすぐ massugu прямо|まえ mae впереди|うしろ ushiro позади
Положение|うえ ue вверху|した shita внизу|なか naka внутри|そと soto снаружи|となり tonari по соседству
Здания|ぎんこう ginkou банк|としょかん toshokan библиотека|がっこう gakkou школа|こうえん kouen парк|えいがかん eigakan кинотеатр
Дни недели|げつようび getsuyoubi понедельник|かようび kayoubi вторник|すいようび suiyoubi среда|もくようび mokuyoubi четверг|きんようび kinyoubi пятница|どようび doyoubi суббота|にちようび nichiyoubi воскресенье
Календарь|こんしゅう konshuu эта неделя|らいしゅう raishuu следующая неделя|せんしゅう senshuu прошлая неделя|まいにち mainichi каждый день|ことし kotoshi этот год
Частота|いつも itsumo всегда|よく yoku часто|ときどき tokidoki иногда|たまに tama-ni изредка|ぜんぜん zenzen совсем (с отрицанием)
Вопросы|だれ dare кто|なに nani что|どこ doko где|いつ itsu когда|どうして doushite почему
Размер и возраст|おおきい ookii большой|ちいさい chiisai маленький|ながい nagai длинный|みじかい mijikai короткий|わかい wakai молодой
Ощущения|あつい atsui жарко|さむい samui холодно (о погоде)|つめたい tsumetai холодный на ощупь|あたたかい atatakai тёплый|すずしい suzushii прохладный
Вкус|あまい amai сладкий|からい karai острый|にがい nigai горький|すっぱい suppai кислый|しおからい shiokarai солёный
Распорядок дня|おきる okiru вставать|ねる neru ложиться спать|あらう arau мыть|はたらく hataraku работать|やすむ yasumu отдыхать
Движение|いく iku идти|くる kuru приходить|かえる kaeru возвращаться|あるく aruku ходить пешком|はしる hashiru бежать
Общение|はなす hanasu говорить|きく kiku слушать|いう iu сказать|こたえる kotaeru отвечать|おしえる oshieru обучать
Досуг|えいが eiga фильм|おんがく ongaku музыка|しゃしん shashin фотография|りょこう ryokou путешествие|うた uta песня
Покупки|おかね okane деньги|ねだん nedan цена|やすい yasui дешёвый|たかい takai дорогой|かう kau покупать"""

KANJI = """Счёт I|一 ichi один|二 ni два|三 san три|四 yon четыре
Счёт II|五 go пять|六 roku шесть|七 nana семь|八 hachi восемь
Большие числа|九 kyuu девять|十 juu десять|百 hyaku сто|千 sen тысяча
Деньги|万 man десять тысяч|円 en иена|百円 hyakuen сто иен|一万円 ichimanen десять тысяч иен
Стихии|火 hi огонь|水 mizu вода|木 ki дерево|土 tsuchi земля
Время суток|朝 asa утро|昼 hiru полдень|夜 yoru ночь|今 ima сейчас
Даты|今日 kyou сегодня|明日 ashita завтра|昨日 kinou вчера|毎日 mainichi каждый день
Часы|一時 ichiji час дня или ночи|二時 niji два часа на часах|半 han половина|五分 gofun пять минут
Стороны света|北 kita север|南 minami юг|東 higashi восток|西 nishi запад
Ориентиры|上 ue верх|下 shita низ|左 hidari левая сторона|右 migi правая сторона
В пространстве|中 naka внутри|外 soto снаружи|前 mae перед|後ろ ushiro позади
Родные|母 haha моя мать|父 chichi мой отец|子 ko ребёнок|人 hito человек
Школа|学校 gakkou школа|学生 gakusei студент|先生 sensei учитель|大学 daigaku университет
Язык|日本 nihon Япония|日本語 nihongo японский язык|本 hon книга|字 ji письменный знак
Части тела|目 me глаз|口 kuchi рот|耳 mimi ухо|手 te рука
Город|駅 eki станция|車 kuruma автомобиль|道 michi дорога|店 mise магазин
Размеры|大きい ookii большой|小さい chiisai маленький|高い takai высокий|長い nagai длинный
В пути|行く iku идти|来る kuru приходить|帰る kaeru возвращаться|入る hairu входить
На занятии|読む yomu читать|書く kaku писать|聞く kiku слушать|話す hanasu говорить
Каждый день|食べる taberu есть|飲む nomu пить|見る miru смотреть|休む yasumu отдыхать"""

# Title, explanation, then three or more Japanese / romaji / translation triples.
GRAMMAR = """です|После существительного です делает фразу вежливой.|ほんです/hon desu/Это книга.|ねこです/neko desu/Это кошка.|がくせいです/gakusei desu/Я студент.
は|Тема стоит перед は. Здесь читаем wa.|これはほんです/kore wa hon desu/Это книга.|わたしはミナです/watashi wa mina desu/Я Мина.|きょうはやすみです/kyou wa yasumi desu/Сегодня выходной.
か|Добавь か в конце вежливого вопроса.|いぬですか/inu desu ka/Это собака?|せんせいですか/sensei desu ka/Вы учитель?|これはなんですか/kore wa nan desu ka/Что это?
じゃありません|Вежливое отрицание после существительного.|みずじゃありません/mizu ja arimasen/Это не вода.|ほんじゃありません/hon ja arimasen/Это не книга.|せんせいじゃありません/sensei ja arimasen/Я не учитель.
の|A の B — предмет B принадлежит A или связан с ним.|わたしのかばん/watashi no kaban/Моя сумка|にほんごのほん/nihongo no hon/Книга по японскому|がっこうのにわ/gakkou no niwa/Школьный сад
も|В значении «тоже» замени は на も.|わたしもいきます/watashi mo ikimasu/Я тоже пойду.|これもください/kore mo kudasai/Дайте и это тоже.|あしたもやすみです/ashita mo yasumi desu/Завтра тоже выходной.
これ・それ・あれ|Выбор зависит от того, к кому ближе предмет.|これがすきです/kore ga suki desu/Мне нравится это рядом со мной.|それがすきです/sore ga suki desu/Мне нравится то рядом с тобой.|あれがすきです/are ga suki desu/Мне нравится вон то.
この・その・あの|После этих слов нужно существительное.|このほん/kono hon/Эта книга у меня|そのかさ/sono kasa/Тот зонт у тебя|あのみせ/ano mise/Вон тот магазин
を|Прямое дополнение перед を. Произноси o.|パンをたべます/pan o tabemasu/Ем хлеб.|えいがをみます/eiga o mimasu/Смотрю фильм.|てがみをかきます/tegami o kakimasu/Пишу письмо.
で — место|Место действия ставь перед で.|うちでよみます/uchi de yomimasu/Читаю дома.|こうえんではしります/kouen de hashirimasu/Бегаю в парке.|みせでかいます/mise de kaimasu/Покупаю в магазине.
で — средство|Перед で можно назвать инструмент или транспорт.|バスでいきます/basu de ikimasu/Еду на автобусе.|はしでたべます/hashi de tabemasu/Ем палочками.|ペンでかきます/pen de kakimasu/Пишу ручкой.
に — время|Точное время действия обозначают с помощью に.|ろくじにおきます/rokuji ni okimasu/Встаю в шесть.|くじにねます/kuji ni nemasu/Ложусь в девять.|しちじにいきます/shichiji ni ikimasu/Иду в семь.
へ — направление|Частицу へ читаем e.|にほんへいきます/nihon e ikimasu/Еду в Японию.|うちへかえります/uchi e kaerimasu/Иду обратно домой.|こちらへどうぞ/kochira e douzo/Сюда, пожалуйста.
と|Между существительными означает «и», перед действием — «вместе с».|パンとみず/pan to mizu/Хлеб и вода|ともだちといきます/tomodachi to ikimasu/Иду с другом.|ははとはなします/haha to hanashimasu/Разговариваю с мамой.
から・まで|Начало отмечай から, конечную точку — まで.|くじから/kuji kara/С девяти|ごじまで/goji made/До пяти|えきからうちまで/eki kara uchi made/От станции до дома
あります|Для неодушевлённых предметов и растений используй あります.|つくえがあります/tsukue ga arimasu/Есть стол.|ほんがあります/hon ga arimasu/Есть книга.|きがあります/ki ga arimasu/Есть дерево.
います|Для людей и животных используй います.|ねこがいます/neko ga imasu/Есть кошка.|いぬがいます/inu ga imasu/Есть собака.|せんせいがいます/sensei ga imasu/Здесь учитель.
が好きです|То, что нравится, отмечается частицей が.|すしがすきです/sushi ga suki desu/Мне нравятся суши.|うたがすきです/uta ga suki desu/Мне нравятся песни.|なにがすきですか/nani ga suki desu ka/Что вам нравится?
い-прилагательные|Перед существительным оставь конечное い.|おおきいいえ/ookii ie/Большой дом|あかいくるま/akai kuruma/Красная машина|あたらしいほん/atarashii hon/Новая книга
な-прилагательные|Перед существительным добавь な. У きれい тоже нужен этот знак.|しずかなまち/shizuka na machi/Тихий город|きれいなはな/kirei na hana/Красивый цветок|べんりなみせ/benri na mise/Удобный магазин
くない|Для отрицания замени конечное い на くない. У いい основа よ-.|さむくないです/samukunai desu/Не холодно.|たかくないです/takakunai desu/Недорого.|よくないです/yokunai desu/Нехорошо.
ません|В отрицании ます заменяется на ません.|のみません/nomimasen/Не пью.|いきません/ikimasen/Не пойду.|たべません/tabemasen/Не ем.
ました|Вежливая форма прошедшего времени заканчивается на ました.|よみました/yomimashita/Прочитал.|かいました/kaimashita/Купил.|みました/mimashita/Посмотрел.
ませんでした|Для отрицания в прошлом используй ませんでした.|きませんでした/kimasen deshita/Не пришёл.|ねませんでした/nemasen deshita/Не спал.|かきませんでした/kakimasen deshita/Не писал.
たい|Убери ます и добавь たい, чтобы сказать о своём желании.|いきたいです/ikitai desu/Хочу пойти.|たべたいです/tabetai desu/Хочу поесть.|みたいです/mitai desu/Хочу посмотреть.
ましょう|Вместо ます добавь ましょう, предлагая сделать что-то вместе.|いきましょう/ikimashou/Пойдёмте.|やすみましょう/yasumimashou/Давайте отдохнём.|はじめましょう/hajimemashou/Давайте начнём.
てください|Форма на て или で плюс ください выражает просьбу.|みてください/mite kudasai/Посмотрите, пожалуйста.|まってください/matte kudasai/Подождите, пожалуйста.|よんでください/yonde kudasai/Прочитайте, пожалуйста.
ています|Действие в процессе передаётся формой на て или で и います.|いまよんでいます/ima yonde imasu/Сейчас читаю.|いまたべています/ima tabete imasu/Сейчас ем.|いまはなしています/ima hanashite imasu/Сейчас разговариваю.
てもいいですか|Спроси разрешение после формы на て или で.|すわってもいいですか/suwatte mo ii desu ka/Можно сесть?|はいってもいいですか/haitte mo ii desu ka/Можно войти?|みてもいいですか/mite mo ii desu ka/Можно посмотреть?
より|В конструкции A は B より … предмет B служит точкой сравнения.|きのうよりあついです/kinou yori atsui desu/Жарче, чем вчера.|バスよりはやいです/basu yori hayai desu/Быстрее автобуса.|これよりやすいです/kore yori yasui desu/Дешевле этого."""

DIALOGUES = """Встреча|おはようございます/ohayou gozaimasu/Доброе утро!|おげんきですか/ogenki desu ka/Как дела?|はい、げんきです/hai genki desu/Спасибо, хорошо.
Знакомство|おなまえは/onamae wa/Ваше имя?|ユキです/yuki desu/Я Юки.|ユキさん、よろしく/yuki san yoroshiku/Юки, рад знакомству!
Откуда вы|どこからきましたか/doko kara kimashita ka/Откуда вы приехали?|おおさかからきました/oosaka kara kimashita/Из Осаки.|そうですか/sou desu ka/Вот как.
Перед уроком|じゅぎょうはなんじからですか/jugyou wa nanji kara desu ka/Во сколько начало урока?|くじからです/kuji kara desu/С девяти часов.|まだじかんがありますね/mada jikan ga arimasu ne/Ещё есть время.
У доски|これはなんとよみますか/kore wa nan to yomimasu ka/Как это читается?|やまとよみます/yama to yomimasu/Читается «яма».|わかりました/wakarimashita/Понятно.
На улице|えきはちかいですか/eki wa chikai desu ka/Станция близко?|はい、すぐそこです/hai sugu soko desu/Да, совсем рядом.|ありがとうございます/arigatou gozaimasu/Большое спасибо.
На платформе|このでんしゃはとうきょうへいきますか/kono densha wa toukyou e ikimasu ka/Этот поезд идёт в Токио?|いいえ、いきません/iie ikimasen/Нет, не идёт.|つぎのでんしゃですか/tsugi no densha desu ka/Тогда следующий?
Такси|どちらまでですか/dochira made desu ka/Куда едем?|えきまでおねがいします/eki made onegai shimasu/До станции, пожалуйста.|はい、わかりました/hai wakarimashita/Хорошо, понял.
В магазине|これはいくらですか/kore wa ikura desu ka/Сколько стоит это?|ごひゃくえんです/gohyaku en desu/Пятьсот иен.|じゃ、これをください/ja kore o kudasai/Тогда дайте это.
Выбор цвета|あおいのはありますか/aoi no wa arimasu ka/Есть синее?|あかいのだけです/akai no dake desu/Есть только красное.|すこしかんがえます/sukoshi kangaemasu/Я немного подумаю.
В пекарне|パンをふたつください/pan o futatsu kudasai/Две булочки, пожалуйста.|ふくろはいりますか/fukuro wa irimasu ka/Нужен пакет?|いいえ、けっこうです/iie kekkou desu/Нет, спасибо.
В ресторане|なんめいさまですか/nanmei sama desu ka/Сколько вас человек?|ふたりです/futari desu/Нас двое.|こちらのせきへどうぞ/kochira no seki e douzo/Проходите к этому столику.
Напитки|なにをのみますか/nani o nomimasu ka/Что будете пить?|コーヒーをおねがいします/koohii o onegai shimasu/Кофе, пожалуйста.|ホットですか/hotto desu ka/Горячий?
За обедом|どうですか/dou desu ka/Как вам?|とてもおいしいです/totemo oishii desu/Очень вкусно.|よかったです/yokatta desu/Я рад.
Договориться о встрече|あしたひまですか/ashita hima desu ka/Вы завтра свободны?|ごごはひまです/gogo wa hima desu/После обеда свободен.|じゃ、にじにあいましょう/ja niji ni aimashou/Тогда встретимся в два.
Кино|えいがをみませんか/eiga o mimasen ka/Не хотите посмотреть фильм?|いいですね/ii desu ne/Хорошая идея.|なにをみましょうか/nani o mimashou ka/Что посмотрим?
Дождь|あめですね/ame desu ne/Дождь, да?|かさがありますか/kasa ga arimasu ka/У вас есть зонт?|はい、あります/hai arimasu/Да, есть.
Потерянная вещь|これはだれのかぎですか/kore wa dare no kagi desu ka/Чей это ключ?|わたしのです/watashi no desu/Мой.|はい、どうぞ/hai douzo/Вот, пожалуйста.
Дома|ただいま/tadaima/Я дома!|おかえりなさい/okaerinasai/С возвращением!|おなかがすきました/onaka ga sukimashita/Я проголодался.
Прощание|もうかえりますか/mou kaerimasu ka/Уже уходите?|はい、またあした/hai mata ashita/Да, до завтра.|きをつけて/ki o tsukete/Береги себя!"""


def extensions():
    for name in ("Хирагана", "Катакана"):
        for line in SOUNDS.splitlines():
            if "|" in line:
                letters, sounds = (part.split() for part in line.split("|"))
                tip = "Маленькие ゃ・ゅ・ょ или ャ・ュ・ョ образуют слог с предыдущим знаком."
            else:
                row, *sounds = line.split()
                letters = list(row)
                tip = "Две черты меняют согласный звук, а кружок у ряда は даёт p."
            if name == "Катакана":
                letters = ["".join(chr(ord(c)+96) for c in k) for k in letters]
            yield Lesson(name + "  " + " ".join(letters), tip,
                         [Card(k, r, "") for k, r in zip(letters, sounds)])
    for block in (WORDS, KANJI):
        for line in block.splitlines():
            title, *rows = line.split("|")
            cards = [Card(*row.split(" ", 2)) for row in rows]
            tip = ("Запомни чтение этого слова. В других сочетаниях оно может меняться."
                   if block == KANJI else "Прочитай вслух. Вспомни перевод, затем проверь себя без подсказки.")
            yield Lesson(title, tip, cards)
    for line in GRAMMAR.splitlines():
        title, hint, *rows = line.split("|")
        yield Lesson(title, hint, [Card(*row.split("/")) for row in rows])
    for line in DIALOGUES.splitlines():
        title, *rows = line.split("|")
        yield Lesson(title, "Прочитай реплики по ролям. Затем перескажи разговор без подсказок.",
                     [Card(*row.split("/")) for row in rows])


def builtins():
    yield from vocabulary(DATA)
    for script in ("Хирагана", "Катакана"):
        for row in ROWS.strip().splitlines():
            chars, *sounds = row.split()
            if script == "Катакана":
                chars = "".join(chr(ord(k) + 96) for k in chars)
            hint = "Прочитай каждый знак вслух. Затем закрой подсказки и пройди тест."
            if sounds[0] == "wa":
                hint = "を и ヲ записывают wo. Частица を обычно звучит как o."
            yield Lesson(script + "  " + chars, hint,
                         [Card(k, r, "") for k, r in zip(chars, sounds)])
    yield from vocabulary(EXTRA)
    yield from extensions()


def add_custom(lessons, path):
    groups = {}
    known = {c.key for lesson in lessons[150:] for c in lesson.cards}
    for n, row in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not row.strip() or row.startswith("#"):
            continue
        fields = [v.strip() for v in row.split("|")]
        if len(fields) != 4 or not all(v and v.isprintable() for v in fields):
            raise ValueError(f"{path}, строка {n} — нужны 4 непустых поля через |")
        name, *parts = fields
        card = Card(*parts)
        if card.key in known:
            raise ValueError(f"{path}, строка {n} — повтор {card.jp}")
        known.add(card.key)
        groups.setdefault(name, []).append(card)
    for name, cards in groups.items():
        lessons.append(Lesson("＋ " + name, "Твоя подборка", cards))


def normalize(s):
    s = unicodedata.normalize("NFKC", s).lower()
    return "".join(ch for ch in s if ch not in " -'’?!。、！？\t")


def accepts(card, answer):
    value = normalize(answer)
    if not value:
        return False
    if card.meaning and value in (normalize(card.jp), READINGS.get(card.jp)):
        return True
    if card.jp in ("ぢ", "ヂ") and value == "di":
        return True
    if card.jp in ("づ", "ヅ") and value == "du":
        return True
    if value == "o" and card.jp in ("を", "ヲ"):
        return True
    reading = normalize(card.reading)
    # ō может представлять и ou, и oo. Проверяем каждый долгий звук отдельно.
    long = {"ā": ("aa",), "ī": ("ii",), "ū": ("uu",), "ē": ("ee", "ei"),
            "ō": ("ou", "oo")}
    for form in (reading, normalize(card.reading.replace(" o ", " wo "))):
        pos = 0
        for ch in value:
            match = next((x for x in long.get(ch, (ch,)) if form.startswith(x, pos)), None)
            if not match:
                break
            pos += len(match)
        else:
            if pos == len(form):
                return True
    return False


class Record(NamedTuple):
    attempts: int = 0
    correct: int = 0
    streak: int = 0
    due: str = ""


def load(path, cards):
    if not path.exists():
        old = path.with_name(".nihon_legacy.json")
        if not old.exists():
            return {}
        data = json.loads(old.read_text(encoding="utf8"))
        if not isinstance(data, dict):
            raise ValueError("Неверный формат старого прогресса")
        return {c.key: checked(data[c.show()] + [""]) for c in cards if c.show() in data}
    data = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("version") != 2 or not isinstance(data.get("cards"), dict):
        raise ValueError("Неизвестный формат прогресса")
    return {k: checked(v) for k, v in data["cards"].items()}


def checked(row):
    if not isinstance(row, list) or len(row) != 4:
        raise ValueError("Повреждена запись прогресса")
    a, b, c, d = row
    if not all(type(x) is int for x in row[:3]) or not 0 <= c <= b <= a or not isinstance(d, str):
        raise ValueError("Некорректная статистика")
    if d:
        date.fromisoformat(d)
    return Record(*row)


def save(path, stats):
    write_data(path, {"version": 2, "cards": stats})


def write_data(path, data):
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(payload, encoding="utf8")
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def advance(record, ok, today):
    streak = record.streak + 1 if ok else 0
    days = INTERVALS[min(streak, len(INTERVALS) - 1)]
    return Record(record.attempts + 1, record.correct + int(ok), streak,
                  (today + timedelta(days=days)).isoformat())


def priority(card, stats, today):
    r = stats.get(card.key)
    if not r:
        return (2, "")
    return (0 if not r.streak else 1 if r.due <= today else 3, r.due)


def choose(deck, stats, limit):
    pool = list(deck)
    random.shuffle(pool)
    today = date.today().isoformat()
    pool.sort(key=lambda c: priority(c, stats, today))
    return pool[:limit]


# Each palette contains background, primary, petal, leaf, muted, text, wood.
THEMES = {
    "Sakura": ("211622", "ff91b8", "ffdae6", "92e4ce", "bd96b1", "fff1f6", "d59a84"),
    "Yozakura": ("14182f", "cbacff", "ffadd6", "87e5f9", "a3abd5", "f1efff", "bb92a9"),
    "Matcha": ("122723", "b5de92", "ffd0ce", "ffe4a1", "91bcac", "f4fff3", "cdab81"),
}
THEME = "Sakura"
MOTION = True
TREE = (
    "          ✿ ❀ ✿",
    "       ❀✿✿❀✿✿❀ ✿",
    "    ✿❀✿✿❀✿❀✿✿❀✿❀✿",
    "   ❀✿❀✿╲✿✿╱✿✿╱❀✿✿❀",
    "      ✿ ╲_╲│╱  ✿",
    "          ╭╯",
    "     ────╱┴╲────",
)


def paint(text, role=5, panel=False):
    if not COLOR:
        return text
    palette = THEMES[THEME]

    def rgb(index):
        return ";".join(map(str, bytes.fromhex(palette[index])))

    bg = f"48;2;{rgb(0)};" if panel else ""
    return f"\033[{bg}38;2;{rgb(role)}m{text}\033[0m"


def color(text, code=96):
    return paint(text, {96: 1, 95: 2, 90: 4, 93: 2, 92: 3}.get(code, 5))


def header(text):
    print(color("\n  ✿  VOID NIHON   /   日本語    •    " + text))
    print(color("  " + "─" * 44, 90))


def width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def tree_frame(tick):
    grid = [list(s.ljust(26)) for s in TREE]
    for x, offset in ((2, 0), (20, 4), (6, 7), (23, 2), (16, 5)):
        y = (tick + offset) % 9
        x += (0, 1, 1, 0, -1, -1)[(tick + x) % 6]
        if y < len(grid) and grid[y][x] == " ":
            grid[y][x] = ("·", "˙", "❀", "·")[(tick + offset) % 4]
    return ["".join(row) for row in grid]


def tree_line(row):
    return "".join(paint(c, 1 if c == "✿" else 2 if c in "❀·˙" else 6, True)
                   for c in row)


def home(seen, total, due, errors, animate):
    size = shutil.get_terminal_size()
    full = COLOR and sys.stdin.isatty() and size.columns >= 64 and size.lines >= 21
    titles = ("Выбрать урок", "Повтор на сегодня", "Мои ошибки", "Новые карточки",
              "Словарь и поиск", "Статистика", "Тема · " + THEME,
              "Анимация · " + ("вкл" if animate else "выкл"))
    if not full:
        header("Японский с нуля")
        print(f"  Встречено {seen}/{total}    Повторить {due}    Ошибки {errors}")
        for i, title in enumerate(titles, 1):
            print(color(f"  {i}  ") + title)
        print("  9  Практика N5      0  Выход")
        return ask("Меню", list("0123456789"))

    left = (size.columns - 62) // 2
    top = max(1, (size.lines - 19) // 3)
    print("\033[2J\033[H" + "\n" * (top - 1), end="")

    def row(*pieces):
        used = sum(width(s) for s, role in pieces)
        line = "".join(paint(s, role, True) for s, role in pieces)
        print(" " * left + line + paint(" " * (62 - used), 5, True))

    filled = round(20 * seen / total)
    labels = [
        ("", 1), ("V O I D   N I H O N", 1), ("日本語   /   " + THEME, 2),
        ("", 1), (f"Карточки   {seen} / {total}", 5),
        ("━" * filled + "┄" * (20 - filled) + f"  {seen/total:.0%}", 3),
        ("", 1),
    ]
    row()
    for branch, (label, role) in zip(tree_frame(0), labels):
        print(" " * left + paint("   ", 5, True) + tree_line(branch)
              + paint("   " + label + " " * (30 - width(label)), role, True))
    row(("    " + "─" * 54, 4))
    row((f"    Повторить  {due}     Ошибки {errors}    ", 3), ("✿  Void Nihon", 4))
    row()
    for n in range(0, 8, 2):
        row((f"    {n+1}  ", 1), (titles[n].ljust(25), 5),
            (f"{n+2}  ", 1), (titles[n+1], 5))
    row()
    row(("    9  ", 1), ("Практика N5", 5), ("              0  ", 1), ("Выход   ·   Enter", 4))
    row()
    print(" " * left + paint("    Меню  › ", 1), end="", flush=True)
    if animate:
        tick = 0
        previous = tree_frame(0)
        while not select.select([sys.stdin], [], [], 0.32)[0]:
            if shutil.get_terminal_size() != size:
                break
            tick += 1
            # Only repaint the tree. Preserve the cursor and the typed answer.
            current = tree_frame(tick)
            lines = [f"\033[{top+1+i};{left+4+j}H" + tree_line(ch)
                     for i, row_text in enumerate(current)
                     for j, ch in enumerate(row_text) if ch != previous[i][j]]
            previous = current
            print("\0337" + "".join(lines) + "\0338", end="", flush=True)
    return ask("", list("0123456789"))


def preferences(path):
    try:
        prefs = json.loads(path.read_text(encoding="utf8"))
        if isinstance(prefs, dict) and prefs.get("theme") in THEMES:
            return prefs["theme"], prefs.get("motion") is True
    except (OSError, ValueError, TypeError):
        pass
    return "Sakura", True


def ask(prompt, allowed=None):
    while True:
        answer = input(color("  " + prompt + " › ", 95) if prompt else "").strip().lower()
        if allowed is None or answer in allowed:
            return answer
        print("  Выбери один из пунктов меню.")


def options(card, deck, cards):
    def label(c):
        return c.meaning or c.reading

    labels = [label(card)]
    used = {card.reading}
    for group in (deck, cards):
        for other in random.sample(group, len(group)):
            if (bool(card.meaning) == bool(other.meaning)
                    and other.jp != card.jp and label(other) not in labels
                    and other.reading not in used):
                used.add(other.reading)
                labels.append(label(other))
                if len(labels) == 4:
                    random.shuffle(labels)
                    return labels, str(labels.index(label(card)) + 1)
    raise ValueError("Недостаточно вариантов")


def question(card, deck, cards, mode):
    print("  0 — закончить    ? — показать ответ и отложить\n")
    if mode == "3":
        print(color("  " + (card.meaning or card.jp), 93))
        while True:
            answer = ask("Ромадзи")
            if answer:
                return None if answer == "0" else accepts(card, answer)
    prompt = card.jp
    if mode == "1" and card.meaning:
        prompt += "   " + card.reading
    print(color("  " + prompt, 93))
    labels, right = options(card, deck, cards)
    for n, label in enumerate(labels, 1):
        print(paint(f"  {n}   ", 1) + label)
    answer = ask("Ответ", list("01234?"))
    return None if answer == "0" else answer == right


def practice(deck, cards, stats, path, limit):
    print("\n  1  С подсказкой ромадзи    2  Без подсказки")
    print("  3  Ввод с клавиатуры       0  Назад")
    mode = ask("Режим", list("0123"))
    if mode == "0":
        return
    batch = choose(deck, stats, limit)
    hits = done = 0
    missed = []
    for n, card in enumerate(batch, 1):
        header(f"{n}/{len(batch)}   •   верно {hits}")
        ok = question(card, deck, cards, mode)
        if ok is None:
            break
        done += 1
        hits += int(ok)
        stats[card.key] = advance(stats.get(card.key, Record()), ok, date.today())
        save(path, stats)
        if not ok:
            missed.append(card)
        if ok and MOTION and COLOR and sys.stdin.isatty():
            for flower in ("·", "❀", "✿"):
                print("\\r  " + paint(flower), end="", flush=True)
                time.sleep(0.055)
            print("\\r", end="")
        print(color("  Верно! " if ok else "  На повтор  ", 92 if ok else 93), card.show())
        if n < len(batch) and ask("Enter — дальше   0 — закончить") == "0":
            break
    if done:
        header(f"Итог   {hits} из {done}")
        for card in missed:
            print("  •", card.show())
        ask("Enter — меню")


SECTIONS = [
    (1, "Первые фразы"), (8, "Хирагана"), (18, "Катакана"),
    (28, "Город и первые кандзи"), (32, "Дополнительные звуки"),
    (46, "Слова на каждый день"), (81, "Чтение кандзи"),
    (101, "Грамматика"), (131, "Диалоги"),
]

CHECK = """わたし（　）ミナです。|は|を|で|へ|Говорящий задаёт тему. は читается wa.
おちゃ（　）のみます。|を|が|へ|に|Чай — прямое дополнение глагола пить.
バス（　）いきます。|で|と|を|の|Средство передвижения обозначает で.
ともだち（　）えいがをみます。 Вместе с другом.|と|に|へ|で|Совместное действие обозначается と.
これは わたし（　）ほんです。|の|へ|を|で|Принадлежность книги выражает の.
しちじ（　）おきます。|に|を|の|へ|Точное время подъёма отмечается に.
へやに ねこが（　）。|います|あります|のみます|よみます|Для присутствия животного подходит います.
つくえのうえに ほんが（　）。|あります|います|かえります|たべます|Книга — неодушевлённый предмет.
きのう パンを（　）。 Вчера я ел хлеб.|たべました|たべます|たべません|たべたいです|Нужно прошедшее время, маркер ました.
（　）まちです。 Тихий город.|しずかな|しずかい|しずかの|しずかに|Перед существительным после しずか нужна な.
これは ほんです（　）。 Это книга?|か|を|に|へ|Вежливый вопрос заканчивается на か.
Как читается 学校？|がっこう|がくせい|せんせい|がこう|В gakkou есть маленькое っ и долгий o.
Как читается 水？|みず|ひ|き|つち|Вода — みず, mizu.
Как записать «книга»?|本|木|休|人|Книга — 本, hon. Обрати внимание на нижнюю черту.
あしたは にちようびです。きょうは なんようびですか。|どようび|げつようび|かようび|きんようび|Если завтра воскресенье, сегодня суббота.
ミナは くじから ごじまで はたらきます。なんじからですか。|くじ|ごじ|しちじ|にじ|から указывает начало, まで — конец.
いぬが にひき、ねこが いっぴき います。ねこは なんびきですか。|いっぴき|にひき|さんびき|よんひき|Две собаки и одна кошка. Вопрос о кошках.
ほんは つくえの したです。ほんは どこですか。|Под столом|На столе|В сумке|У двери|した означает «под», うえ — «на».
Как вежливо попросить подождать?|まってください|みてください|よんでください|きいてください|まつ — ждать. Форма просьбы — まってください.
Как сказать «давайте начнём»?|はじめましょう|はじめました|はじめません|はじめたいです|ましょう предлагает совместное действие."""


def checkpoint(limit):
    header("Практика N5   /   авторские вопросы")
    bank = CHECK.splitlines()
    hits = done = 0
    mistakes = []
    for n, row in enumerate(random.sample(bank, min(limit, len(bank))), 1):
        prompt, right, *rest = row.split("|")
        explanation = rest.pop()
        variants = [right] + rest
        random.shuffle(variants)
        print(paint(f"\n  {n}   {prompt}", 2))
        for i, answer in enumerate(variants, 1):
            print(f"  {i}   {answer}")
        pick = ask("Ответ, 0 — завершить", list("01234"))
        if pick == "0":
            break
        done += 1
        ok = variants[int(pick)-1] == right
        hits += int(ok)
        if not ok:
            mistakes.append((prompt, right))
        print(paint("  Верно! " if ok else f"  Ответ — {right}. ", 3), explanation)
    for prompt, right in mistakes:
        print("  •", prompt, "→", right)
    ask(f"Итог {hits}/{done}   Enter — меню")


def select_lesson(lessons, stats):
    first = 1
    while True:
        header("Карта курса")
        sections = SECTIONS + ([(151, "Мои подборки")] if len(lessons) > 150 else [])
        for i, (start, name) in enumerate(sections):
            end = sections[i+1][0]-1 if i+1 < len(sections) else len(lessons)
            print(f"  {start:3}–{end:<3}   {name}")
        print(paint("\n  Введи номер урока или + / - для листания", 3))
        for n in range(first, min(len(lessons)+1, first+10)):
            lesson = lessons[n-1]
            count = sum(c.key in stats for c in lesson.cards)
            print(paint(f"  {n:3}   ", 1) + f"{count:2}/{len(lesson.cards)}   {lesson.title}")
        key = ask("Номер, / — поиск, 0 — меню")
        if key == "0":
            return 0
        if key == "/":
            query = ask("Название или слово")
            found = [n for n, lesson in enumerate(lessons, 1)
                     if query in lesson.title.lower() or any(query in c.show().lower() for c in lesson.cards)]
            for n in found:
                print(f"  {n:3}   {lessons[n-1].title}")
            if found:
                key = ask("Номер или 0 — к списку", ["0"] + list(map(str, found)))
                if key != "0":
                    return int(key)
            else:
                ask("Совпадений нет. Enter — к списку")
        elif key == "+":
            first = first+10 if first+10 <= len(lessons) else 1
        elif key == "-":
            first = first-10 if first > 1 else (len(lessons)-1)//10*10+1
        elif key in map(str, range(1, len(lessons)+1)):
            return int(key)


# Accept hiragana when answering kanji cards.
READINGS = dict(pair.split(":") for pair in """
山:やま 川:かわ 月:つき 空:そら 花:はな 雨:あめ
一:いち 二:に 三:さん 四:よん 五:ご 六:ろく 七:なな 八:はち
九:きゅう 十:じゅう 百:ひゃく 千:せん 万:まん 円:えん 百円:ひゃくえん 一万円:いちまんえん
火:ひ 水:みず 木:き 土:つち 朝:あさ 昼:ひる 夜:よる 今:いま
今日:きょう 明日:あした 昨日:きのう 毎日:まいにち 一時:いちじ 二時:にじ 半:はん 五分:ごふん
北:きた 南:みなみ 東:ひがし 西:にし 上:うえ 下:した 左:ひだり 右:みぎ
中:なか 外:そと 前:まえ 後ろ:うしろ 母:はは 父:ちち 子:こ 人:ひと
学校:がっこう 学生:がくせい 先生:せんせい 大学:だいがく 日本:にほん 日本語:にほんご 本:ほん 字:じ
目:め 口:くち 耳:みみ 手:て 駅:えき 車:くるま 道:みち 店:みせ
大きい:おおきい 小さい:ちいさい 高い:たかい 長い:ながい 行く:いく 来る:くる 帰る:かえる 入る:はいる
読む:よむ 書く:かく 聞く:きく 話す:はなす 食べる:たべる 飲む:のむ 見る:みる 休む:やすむ
""".split())


def view_lesson(index, lesson):
    for i, card in enumerate(lesson.cards, 1):
        role = ("A" if i % 2 else "B") if 131 <= index <= 150 else ""
        role = f"{i} {role}".rstrip()
        print(paint(f"  {role}   ", 1) + paint(card.jp, 2) + "    " + card.reading)
        if 131 <= index <= 150:
            if ask("Enter — перевод, 0 — назад", ["", "0"]) == "0":
                return False
        if card.meaning:
            print("      " + card.meaning)
    return ask("Enter — тест, 0 — назад", ["", "0"]) == ""


def run(args):
    global THEME, MOTION
    settings = Path.home() / ".void_nihon_theme.json"
    saved_theme, saved_motion = preferences(settings)
    THEME = args.theme or saved_theme
    MOTION = saved_motion and not args.no_animation
    lessons = list(builtins())
    if args.deck:
        add_custom(lessons, args.deck)
    unique = {}
    for lesson in lessons:
        for card in lesson.cards:
            unique.setdefault(card.key, card)
    cards = list(unique.values())
    path = Path.home() / ".void_nihon_v2.json"
    stats = load(path, cards)
    direct = args.lesson
    if direct is not None and not 1 <= direct <= len(lessons):
        raise ValueError(f"Укажи урок от 1 до {len(lessons)}")
    while True:
        today = date.today().isoformat()
        seen = [c for c in cards if c.key in stats]
        due = [c for c in seen if stats[c.key].due <= today]
        errors = [c for c in seen if not stats[c.key].streak]
        new = [c for c in cards if c.key not in stats]
        action = "1" if direct else home(len(seen), len(cards), len(due), len(errors), MOTION)
        if action in ("7", "8"):
            if action == "7":
                names = list(THEMES)
                THEME = names[(names.index(THEME)+1) % len(names)]
                saved_theme = THEME
            else:
                MOTION = not MOTION
                saved_motion = MOTION
            write_data(settings, {"theme": saved_theme, "motion": saved_motion})
            continue
        if action == "0":
            return
        if action == "1":
            index = direct or select_lesson(lessons, stats)
            direct = None
            if not index:
                continue
            lesson = lessons[index-1]
            header(lesson.title)
            print(" ", lesson.hint)
            choice = ask("1 — карточки   2 — сразу тест   0 — назад", list("012"))
            if choice == "0":
                continue
            if choice == "1" and not view_lesson(index, lesson):
                continue
            practice(lesson.cards, cards, stats, path, args.limit)
        elif action in ("2", "3", "4"):
            group = {"2": due, "3": errors, "4": new}[action]
            if group:
                practice(group, cards, stats, path, args.limit)
            else:
                ask("Здесь пока пусто. Уроки доступны в разделе 1. Enter — меню")
        elif action == "9":
            checkpoint(args.limit)
        elif action == "5":
            query = normalize(ask("Слово, чтение или перевод"))
            found = [c for c in cards if any(query in normalize(v) for v in c)]
            for c in found:
                print(" ", c.show())
            ask(f"Найдено {len(found)}   Enter — меню")
        else:
            header("Прогресс")
            records = [stats[c.key] for c in seen]
            total = sum(r.attempts for r in records)
            good = sum(r.correct for r in records)
            print(f"  Верно {good}/{total}   •   {good/max(1,total):.0%}")
            print("  Два верных ответа подряд или больше:", sum(r.streak >= 2 for r in records))
            future = [r.due for r in records if r.due > today]
            if future:
                print("  Ближайший повтор после сегодня:", min(future))
            print("  Файл прогресса:", path)
            ask("Enter — меню")


def main():
    global COLOR
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lesson", type=int, help="открыть урок по номеру")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--limit", type=int, default=6, help="вопросов за раунд (1–100)")
    parser.add_argument("--deck", type=Path, help="файл своих уроков")
    parser.add_argument("--no-color", action="store_true", help="отключить цвета")
    parser.add_argument("--theme", choices=THEMES, help="цветовая тема")
    parser.add_argument("--no-animation", action="store_true", help="без движения")
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error("Укажи от 1 до 100 вопросов")
    COLOR = COLOR and not args.no_color and os.getenv("TERM") != "dumb"
    try:
        run(args)
    except (EOFError, KeyboardInterrupt):
        print()
    except (ValueError, OSError, TypeError) as error:
        sys.exit(f"Ошибка данных или файла. Проверь путь и формат. {error}")
    print("  またね   •   До встречи!")


if __name__ == "__main__":
    main()
