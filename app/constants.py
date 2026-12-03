"""Static metadata for Tokyo Disney Resort parks, attractions, and weather codes."""

from __future__ import annotations

from dataclasses import dataclass
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")

RESORT_ENTITY_ID = "faff60df-c766-4470-8adb-dee78e813f42"

WEEKDAY_JA_LABELS: list[str] = ["月", "火", "水", "木", "金", "土", "日"]


@dataclass(frozen=True)
class ParkInfo:
    code: str
    entity_id: str
    name_en: str
    name_ja: str
    latitude: float
    longitude: float


PARKS: dict[str, ParkInfo] = {
    "tdl": ParkInfo(
        code="tdl",
        entity_id="3cc919f1-d16d-43e0-8c3f-1dd269bd1a42",
        name_en="Tokyo Disneyland",
        name_ja="東京ディズニーランド",
        latitude=35.632896,
        longitude=139.880394,
    ),
    "tds": ParkInfo(
        code="tds",
        entity_id="67b290d5-3478-4f23-b601-2f8fb71ba803",
        name_en="Tokyo DisneySea",
        name_ja="東京ディズニーシー",
        latitude=35.626411,
        longitude=139.885099,
    ),
}

# Japanese display names mapped from ThemeParks.wiki canonical English attraction names
ATTRACTION_JA_NAMES: dict[str, str] = {
    # Tokyo Disneyland
    "Enchanted Tale of Beauty and the Beast": "美女と野獣“魔法のものがたり”",
    "The Happy Ride with Baymax": "ベイマックスのハッピーライド",
    "Splash Mountain": "スプラッシュ・マウンテン",
    "Big Thunder Mountain": "ビッグサンダー・マウンテン",
    "Pooh's Hunny Hunt": "プーさんのハニーハント",
    "Monsters, Inc. Ride & Go Seek!": "モンスターズ・インク“ライド＆ゴーシーク！”",
    "Haunted Mansion “Holiday Nightmare”": "ホーンテッドマンション",
    "Haunted Mansion": "ホーンテッドマンション",
    "Peter Pan's Flight": "ピーターパン空の旅",
    "Pirates of the Caribbean": "カリブの海賊",
    "Jungle Cruise: Wildlife Expeditions": "ジャングルクルーズ：ワイルドライフ・エクスペディション",
    "Star Tours: The Adventures Continue": "スター・ツアーズ：ザ・アドベンチャーズ・コンティニュー",
    "Roger Rabbit's Car Toon Spin": "ロジャーラビットのカートゥーンスピン",
    "“it's a small world”": "イッツ・ア・スモールワールド",
    "Dumbo The Flying Elephant": "空飛ぶダンボ",
    "Gadget's Go Coaster": "ガジェットのゴーコースター",
    "Mickey's PhilharMagic": "ミッキーのフィルハーマジック",
    "Pinocchio's Daring Journey": "ピノキオの冒険旅行",
    "Snow White's Adventures": "白雪姫と七人のこびと",
    "Alice's Tea Party": "アリスのティーパーティー",
    "Castle Carrousel": "キャッスルカルーセル",
    "Western River Railroad": "ウエスタンリバー鉄道",
    "Mark Twain Riverboat": "蒸気船マークトウェイン号",
    "Beaver Brothers Explorer Canoes": "ビーバーブラザーズのカヌー探険",
    "Tom Sawyer Island Rafts": "トムソーヤ島いかだ",
    "Country Bear Theater": "カントリーベア・シアター",
    "Stitch Encounter": "スティッチ・エンカウンター",
    "The Enchanted Tiki Room: Stitch Presents “Aloha E Komo Mai!”": "魅惑のチキルーム：スティッチ・プレゼンツ“アロハ・エ・コモ・マイ！”",
    "Cinderella's Fairy Tale Hall": "シンデレラのフェアリーテイル・ホール",
    "Swiss Family Treehouse": "スイスファミリー・ツリーハウス",
    "Westernland Shootin' Gallery": "ウエスタンランド・シューティングギャラリー",
    "Omnibus": "オムニバス",
    "Minnie's House": "ミニーの家",
    "Donald's Boat": "ドナルドのボート",
    "Chip 'n Dale's Treehouse": "チップとデールのツリーハウス",
    "Goofy's Paint 'n' Play House": "グーフィーのペイント＆プレイハウス",
    "Toon Park": "トゥーンパーク",
    "Penny Arcade": "ペニーアーケード",
    # Tokyo DisneySea
    "Anna and Elsa's Frozen Journey": "アナとエルサのフローズンジャーニー",
    "Rapunzel's Lantern Festival": "ラプンツェルのランタンフェスティバル",
    "Peter Pan's Never Land Adventure": "ピーターパンのネバーランドアドベンチャー",
    "Fairy Tinker Bell's Busy Buggies": "フェアリー・ティンカーベルのビジーバギー",
    "Soaring: Fantastic Flight": "ソアリン：ファンタスティック・フライト",
    "Toy Story Mania!": "トイ・ストーリー・マニア！",
    "Journey to the Center of the Earth": "センター・オブ・ジ・アース",
    "Tower of Terror": "タワー・オブ・テラー",
    "Indiana Jones Adventure®: Temple of the Crystal Skull": "インディ・ジョーンズ・アドベンチャー：クリスタルスカルの魔宮",
    "Raging Spirits": "レイジングスピリッツ",
    "20,000 Leagues Under the Sea": "海底2万マイル",
    "Nemo & Friends SeaRider": "ニモ＆フレンズ・シーライダー",
    "Turtle Talk": "タートル・トーク",
    "The Magic Lamp Theater": "マジックランプシアター",
    "Sindbad's Storybook Voyage": "シンドバッド・ストーリーブック・ヴォヤッジ",
    "Jasmine's Flying Carpets": "ジャスミンのフライングカーペット",
    "Caravan Carousel": "キャラバンカルーセル",
    "Flounder's Flying Fish Coaster": "フランダーのフライングフィッシュコースター",
    "Scuttle's Scooters": "スカットルのスクーター",
    "Blowfish Balloon Race": "ブローフィッシュ・バルーンレース",
    "Jumpin' Jellyfish": "ジャンピン・ジェリーフィッシュ",
    "The Whirlpool": "ワールプール",
    "Ariel's Playground": "アリエルのプレイグラウンド",
    "Mermaid Lagoon Theater": "マーメイドラグーンシアター",
    "Venetian Gondolas": "ヴェネツィアン・ゴンドラ",
    "Big City Vehicles": "ビッグシティ・ヴィークル",
    "Fortress Explorations": "フォートレス・エクスプロレーション",
    "The Leonardo Challenge": "ザ・レオナルドチャレンジ",
    "DisneySea Electric Railway (American Waterfront)": "ディズニーシー・エレクトリックレールウェイ（アメリカンウォーターフロント）",
    "DisneySea Electric Railway (Port Discovery)": "ディズニーシー・エレクトリックレールウェイ（ポートディスカバリー）",
    "DisneySea Transit Steamer Line (Mediterranean Harbor)": "ディズニーシー・トランジットスチーマーライン（メディテレーニアンハーバー）",
    "DisneySea Transit Steamer Line (American Waterfront)": "ディズニーシー・トランジットスチーマーライン（アメリカンウォーターフロント）",
    "DisneySea Transit Steamer Line (Lost River Delta)": "ディズニーシー・トランジットスチーマーライン（ロストリバーデルタ）",
}

# Outdoor or weather-exposed attractions (sensitive to rain / strong wind)
OUTDOOR_ATTRACTIONS: set[str] = {
    "Splash Mountain",
    "Big Thunder Mountain",
    "Dumbo The Flying Elephant",
    "Gadget's Go Coaster",
    "Alice's Tea Party",
    "Western River Railroad",
    "Mark Twain Riverboat",
    "Beaver Brothers Explorer Canoes",
    "Tom Sawyer Island Rafts",
    "Jungle Cruise: Wildlife Expeditions",
    "Omnibus",
    "Swiss Family Treehouse",
    "Toon Park",
    "Raging Spirits",
    "Flounder's Flying Fish Coaster",
    "Scuttle's Scooters",
    "Jasmine's Flying Carpets",
    "Venetian Gondolas",
    "Big City Vehicles",
    "Fairy Tinker Bell's Busy Buggies",
    "Journey to the Center of the Earth",
    "DisneySea Electric Railway (American Waterfront)",
    "DisneySea Electric Railway (Port Discovery)",
    "DisneySea Transit Steamer Line (Mediterranean Harbor)",
    "DisneySea Transit Steamer Line (American Waterfront)",
    "DisneySea Transit Steamer Line (Lost River Delta)",
}

# Known Tokyo Disney Resort Single Rider eligible attractions
SINGLE_RIDER_ATTRACTIONS: set[str] = {
    "Indiana Jones Adventure®: Temple of the Crystal Skull",
    "Raging Spirits",
}

# Cold-start weekday midday baseline wait times (minutes) used when DB history is sparse
BASELINE_PEAK_WAIT_MINUTES: dict[str, int] = {
    # TDL
    "Enchanted Tale of Beauty and the Beast": 110,
    "The Happy Ride with Baymax": 75,
    "Splash Mountain": 65,
    "Pooh's Hunny Hunt": 65,
    "Big Thunder Mountain": 60,
    "Monsters, Inc. Ride & Go Seek!": 55,
    "Haunted Mansion “Holiday Nightmare”": 45,
    "Haunted Mansion": 40,
    "Peter Pan's Flight": 40,
    "Dumbo The Flying Elephant": 35,
    "Roger Rabbit's Car Toon Spin": 30,
    "Gadget's Go Coaster": 25,
    "Jungle Cruise: Wildlife Expeditions": 25,
    "Pirates of the Caribbean": 20,
    "“it's a small world”": 20,
    "Star Tours: The Adventures Continue": 15,
    # TDS
    "Anna and Elsa's Frozen Journey": 150,
    "Soaring: Fantastic Flight": 125,
    "Journey to the Center of the Earth": 110,
    "Toy Story Mania!": 100,
    "Tower of Terror": 90,
    "Rapunzel's Lantern Festival": 85,
    "Indiana Jones Adventure®: Temple of the Crystal Skull": 85,
    "Peter Pan's Never Land Adventure": 75,
    "Raging Spirits": 70,
    "Fairy Tinker Bell's Busy Buggies": 45,
    "20,000 Leagues Under the Sea": 35,
    "Nemo & Friends SeaRider": 30,
    "Turtle Talk": 30,
    "Flounder's Flying Fish Coaster": 25,
    "The Magic Lamp Theater": 20,
    "Sindbad's Storybook Voyage": 15,
}

# WMO weather interpretation codes (Open-Meteo standard)
WMO_WEATHER_CODES: dict[int, tuple[str, str, str]] = {
    0: ("快晴", "Clear sky", "clear"),
    1: ("晴れ", "Mainly clear", "clear"),
    2: ("一部曇り", "Partly cloudy", "cloudy"),
    3: ("曇り", "Overcast", "cloudy"),
    45: ("霧", "Fog", "cloudy"),
    48: ("着氷性の霧", "Depositing rime fog", "cloudy"),
    51: ("弱い霧雨", "Light drizzle", "light_rain"),
    53: ("霧雨", "Moderate drizzle", "light_rain"),
    55: ("強い霧雨", "Dense drizzle", "rain"),
    56: ("弱い着氷性の霧雨", "Light freezing drizzle", "rain"),
    57: ("強い着氷性の霧雨", "Dense freezing drizzle", "rain"),
    61: ("弱い雨", "Slight rain", "light_rain"),
    63: ("雨", "Moderate rain", "rain"),
    65: ("強い雨", "Heavy rain", "heavy_rain"),
    66: ("弱い着氷性の雨", "Light freezing rain", "rain"),
    67: ("強い着氷性の雨", "Heavy freezing rain", "heavy_rain"),
    71: ("弱い雪", "Slight snow fall", "heavy_rain"),
    73: ("雪", "Moderate snow fall", "heavy_rain"),
    75: ("大雪", "Heavy snow fall", "heavy_rain"),
    77: ("霧雪", "Snow grains", "rain"),
    80: ("弱いにわか雨", "Slight rain showers", "light_rain"),
    81: ("にわか雨", "Moderate rain showers", "rain"),
    82: ("激しいにわか雨", "Violent rain showers", "heavy_rain"),
    85: ("弱いにわか雪", "Slight snow showers", "rain"),
    86: ("強いにわか雪", "Heavy snow showers", "heavy_rain"),
    95: ("雷雨", "Thunderstorm", "heavy_rain"),
    96: ("ひょうを伴う雷雨", "Thunderstorm with slight hail", "heavy_rain"),
    99: ("激しい雷雨", "Thunderstorm with heavy hail", "heavy_rain"),
}


def get_ja_name(name_en: str) -> str:
    return ATTRACTION_JA_NAMES.get(name_en, name_en)


def is_outdoor(name_en: str) -> bool:
    return name_en in OUTDOOR_ATTRACTIONS


def is_single_rider_known(name_en: str) -> bool:
    return name_en in SINGLE_RIDER_ATTRACTIONS


def decode_wmo_code(code: int | None) -> tuple[str, str, str]:
    if code is None:
        return ("不明", "Unknown", "unknown")
    return WMO_WEATHER_CODES.get(code, (f"天気コード({code})", f"Weather code {code}", "unknown"))
