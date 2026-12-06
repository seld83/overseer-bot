CATEGORIES = {
    "science": "🔬 Science",
    "geography": "🌍 Geography",
    "history": "📜 History",
    "animals": "🐾 Animals",
    "food": "🍰 Food & Drink",
    "movies": "🎬 Movies & TV",
    "music": "🎵 Music",
    "games": "🎮 Video Games",
}

# (question, answer, [wrong, wrong, wrong]) — answers are short so they also work typed for /jeopardy
CAT_BANK = {
    "science": {
        "easy": [
            ("What gas do humans need to breathe to stay alive?", "Oxygen", ["Helium", "Nitrogen", "Carbon dioxide"]),
            ("What is the closest star to Earth?", "The Sun", ["Polaris", "Sirius", "Betelgeuse"]),
            ("What force keeps us on the ground?", "Gravity", ["Magnetism", "Friction", "Wind"]),
            ("At what temperature in Celsius does water boil at sea level?", "100", ["50", "90", "212"]),
            ("What part of a plant soaks up water from the soil?", "Roots", ["Leaves", "Petals", "Stem"]),
        ],
        "medium": [
            ("What is the chemical symbol for gold?", "Au", ["Ag", "Gd", "Go"]),
            ("What is the hardest natural substance on Earth?", "Diamond", ["Quartz", "Iron", "Granite"]),
            ("How many bones are in the adult human body?", "206", ["180", "212", "250"]),
            ("What planet has the most moons as of 2024?", "Saturn", ["Jupiter", "Uranus", "Neptune"]),
            ("What organ pumps blood around the body?", "Heart", ["Liver", "Lungs", "Kidney"]),
        ],
        "hard": [
            ("What is the most abundant gas in Earth's atmosphere?", "Nitrogen", ["Oxygen", "Argon", "Carbon dioxide"]),
            ("What particle in an atom has no electric charge?", "Neutron", ["Proton", "Electron", "Positron"]),
            ("What is the powerhouse of the cell?", "Mitochondria", ["Nucleus", "Ribosome", "Golgi body"]),
            ("What element has the atomic number 1?", "Hydrogen", ["Helium", "Lithium", "Oxygen"]),
            ("What is the SI unit of electrical resistance?", "Ohm", ["Volt", "Ampere", "Watt"]),
        ],
        "extreme": [
            ("What is the only metal that is liquid at room temperature?", "Mercury", ["Gallium", "Cesium", "Lead"]),
            ("What scientist proposed the three laws of motion?", "Isaac Newton", ["Galileo", "Albert Einstein", "Johannes Kepler"]),
            ("What is the chemical symbol for tungsten?", "W", ["Tu", "Tg", "Tn"]),
            ("What is the name of the boundary around a black hole beyond which nothing escapes?", "Event horizon", ["Photon sphere", "Singularity", "Accretion disk"]),
            ("What blood type is known as the universal donor?", "O negative", ["AB positive", "A negative", "B positive"]),
        ],
    },
    "geography": {
        "easy": [
            ("What is the capital of France?", "Paris", ["Lyon", "Nice", "Marseille"]),
            ("What is the longest river in South America?", "Amazon", ["Orinoco", "Parana", "Colorado"]),
            ("Which continent is Egypt in?", "Africa", ["Asia", "Europe", "South America"]),
            ("What country is shaped like a boot?", "Italy", ["Spain", "Greece", "Portugal"]),
            ("What is the capital of the United States?", "Washington D.C.", ["New York", "Los Angeles", "Chicago"]),
        ],
        "medium": [
            ("What is the capital of Canada?", "Ottawa", ["Toronto", "Vancouver", "Montreal"]),
            ("What is the largest desert in the world that is hot?", "Sahara", ["Gobi", "Kalahari", "Mojave"]),
            ("What country has the most people in the world as of 2024?", "India", ["China", "USA", "Indonesia"]),
            ("What is the tallest mountain on Earth above sea level?", "Mount Everest", ["K2", "Kilimanjaro", "Denali"]),
            ("What is the capital of Australia?", "Canberra", ["Sydney", "Melbourne", "Perth"]),
        ],
        "hard": [
            ("What is the smallest country in the world?", "Vatican City", ["Monaco", "San Marino", "Malta"]),
            ("What is the capital of Turkey?", "Ankara", ["Istanbul", "Izmir", "Antalya"]),
            ("Which African country has the largest population?", "Nigeria", ["Egypt", "Ethiopia", "South Africa"]),
            ("What is the deepest lake in the world?", "Lake Baikal", ["Lake Superior", "Lake Tanganyika", "Caspian Sea"]),
            ("What river runs through Baghdad?", "Tigris", ["Euphrates", "Nile", "Jordan"]),
        ],
        "extreme": [
            ("What is the capital of Kazakhstan?", "Astana", ["Almaty", "Tashkent", "Bishkek"]),
            ("What is the driest non-polar desert on Earth?", "Atacama", ["Sahara", "Namib", "Gobi"]),
            ("What country has the most islands in the world?", "Sweden", ["Indonesia", "Philippines", "Canada"]),
            ("What is the capital of Bhutan?", "Thimphu", ["Paro", "Kathmandu", "Punakha"]),
            ("Mount Kilimanjaro is in which country?", "Tanzania", ["Kenya", "Uganda", "Ethiopia"]),
        ],
    },
    "history": {
        "easy": [
            ("Who was the first President of the United States?", "George Washington", ["Abraham Lincoln", "Thomas Jefferson", "John Adams"]),
            ("What ship sank in 1912 after hitting an iceberg?", "Titanic", ["Lusitania", "Britannic", "Olympic"]),
            ("What ancient people built the pyramids of Giza?", "Egyptians", ["Romans", "Greeks", "Mayans"]),
            ("In what country did the Olympic Games begin?", "Greece", ["Italy", "Egypt", "France"]),
            ("Who was the first person to walk on the Moon?", "Neil Armstrong", ["Buzz Aldrin", "Yuri Gagarin", "John Glenn"]),
        ],
        "medium": [
            ("In what year did World War II end?", "1945", ["1939", "1944", "1950"]),
            ("What wall fell in 1989?", "Berlin Wall", ["Great Wall", "Hadrian's Wall", "Western Wall"]),
            ("Who was the queen of ancient Egypt famous for her romance with Mark Antony?", "Cleopatra", ["Nefertiti", "Hatshepsut", "Isis"]),
            ("What empire was ruled by Julius Caesar?", "Roman Empire", ["Ottoman Empire", "Persian Empire", "Mongol Empire"]),
            ("What year did Christopher Columbus first reach the Americas?", "1492", ["1066", "1607", "1776"]),
        ],
        "hard": [
            ("Who wrote the Declaration of Independence?", "Thomas Jefferson", ["Benjamin Franklin", "John Adams", "James Madison"]),
            ("What was the name of the first artificial satellite?", "Sputnik", ["Explorer", "Vostok", "Apollo"]),
            ("Which French queen was executed during the French Revolution?", "Marie Antoinette", ["Catherine de Medici", "Josephine", "Anne of Austria"]),
            ("What year did the Berlin Wall fall?", "1989", ["1985", "1991", "1979"]),
            ("Who was the leader of the Mongol Empire that started its conquests?", "Genghis Khan", ["Kublai Khan", "Attila", "Tamerlane"]),
        ],
        "extreme": [
            ("In what year was the Magna Carta signed?", "1215", ["1066", "1314", "1492"]),
            ("What was the name of the code machine used by Nazi Germany?", "Enigma", ["Lorenz", "Purple", "Colossus"]),
            ("Who was the last Tsar of Russia?", "Nicholas II", ["Alexander III", "Peter the Great", "Ivan IV"]),
            ("What ancient city was buried by Mount Vesuvius in 79 AD?", "Pompeii", ["Rome", "Athens", "Carthage"]),
            ("What treaty ended World War I?", "Treaty of Versailles", ["Treaty of Paris", "Treaty of Ghent", "Treaty of Vienna"]),
        ],
    },
    "animals": {
        "easy": [
            ("What is the largest animal on Earth?", "Blue whale", ["Elephant", "Giraffe", "Great white shark"]),
            ("What animal is known as the King of the Jungle?", "Lion", ["Tiger", "Gorilla", "Elephant"]),
            ("What do pandas mostly eat?", "Bamboo", ["Fish", "Berries", "Grass"]),
            ("What is a baby dog called?", "Puppy", ["Kitten", "Cub", "Foal"]),
            ("What bird is known for copying human speech?", "Parrot", ["Pigeon", "Owl", "Crow"]),
        ],
        "medium": [
            ("What is the fastest land animal?", "Cheetah", ["Lion", "Horse", "Gazelle"]),
            ("How many hearts does an octopus have?", "3", ["1", "2", "4"]),
            ("What is a group of lions called?", "Pride", ["Pack", "Herd", "Flock"]),
            ("What mammal can truly fly?", "Bat", ["Flying squirrel", "Sugar glider", "Lemur"]),
            ("What animal has black and white stripes and lives in Africa?", "Zebra", ["Okapi", "Tapir", "Skunk"]),
        ],
        "hard": [
            ("What is the only mammal that lays eggs besides the echidna?", "Platypus", ["Kangaroo", "Armadillo", "Pangolin"]),
            ("What is a baby kangaroo called?", "Joey", ["Kit", "Pup", "Calf"]),
            ("What color is a polar bear's skin?", "Black", ["White", "Pink", "Grey"]),
            ("What is the largest species of shark?", "Whale shark", ["Great white", "Basking shark", "Tiger shark"]),
            ("How many legs does a lobster have?", "10", ["6", "8", "12"]),
        ],
        "extreme": [
            ("What animal has the longest pregnancy of any mammal?", "Elephant", ["Blue whale", "Giraffe", "Rhino"]),
            ("What is a group of crows called?", "Murder", ["Parliament", "Gaggle", "Murmuration"]),
            ("What is the only bird that can fly backwards?", "Hummingbird", ["Kingfisher", "Swift", "Sparrow"]),
            ("What tiny animal can survive in outer space and is called a water bear?", "Tardigrade", ["Rotifer", "Krill", "Amoeba"]),
            ("What is a group of owls called?", "Parliament", ["Murder", "Pod", "Colony"]),
        ],
    },
    "food": {
        "easy": [
            ("What fruit is used to make wine?", "Grapes", ["Apples", "Cherries", "Plums"]),
            ("What is the main ingredient in french fries?", "Potato", ["Corn", "Rice", "Carrot"]),
            ("What country is pizza originally from?", "Italy", ["USA", "Greece", "France"]),
            ("What yellow fruit do monkeys famously love?", "Banana", ["Lemon", "Mango", "Pineapple"]),
            ("What is tofu made from?", "Soybeans", ["Rice", "Wheat", "Peanuts"]),
        ],
        "medium": [
            ("What is the most stolen food in the world?", "Cheese", ["Chocolate", "Bread", "Steak"]),
            ("What country does sushi come from?", "Japan", ["China", "Korea", "Thailand"]),
            ("What nut is used to make marzipan?", "Almond", ["Walnut", "Cashew", "Peanut"]),
            ("What spice gives curry its yellow color?", "Turmeric", ["Saffron", "Paprika", "Cumin"]),
            ("What drink is made from fermented tea and a SCOBY?", "Kombucha", ["Kefir", "Chai", "Matcha"]),
        ],
        "hard": [
            ("What is the most expensive spice by weight?", "Saffron", ["Vanilla", "Cardamom", "Cinnamon"]),
            ("What Mexican dip is made from mashed avocado?", "Guacamole", ["Salsa", "Queso", "Pico de gallo"]),
            ("What type of pasta is shaped like little ears?", "Orecchiette", ["Farfalle", "Penne", "Fusilli"]),
            ("What is the main ingredient in hummus?", "Chickpeas", ["Lentils", "Black beans", "Peas"]),
            ("What fruit has its seeds on the outside?", "Strawberry", ["Raspberry", "Kiwi", "Fig"]),
        ],
        "extreme": [
            ("What is the Japanese word for raw sliced fish served without rice?", "Sashimi", ["Nigiri", "Maki", "Tempura"]),
            ("What French sauce is made from butter, egg yolks and lemon juice?", "Hollandaise", ["Bechamel", "Veloute", "Bearnaise"]),
            ("What country invented the croissant's ancestor, the kipferl?", "Austria", ["France", "Germany", "Switzerland"]),
            ("What chili pepper was once rated the world's hottest by Guinness before Pepper X?", "Carolina Reaper", ["Ghost pepper", "Habanero", "Scotch bonnet"]),
            ("What grain is used to make traditional Japanese sake?", "Rice", ["Barley", "Wheat", "Millet"]),
        ],
    },
    "movies": {
        "easy": [
            ("What is the name of the snowman in Frozen?", "Olaf", ["Sven", "Kristoff", "Hans"]),
            ("What color is Shrek?", "Green", ["Blue", "Brown", "Yellow"]),
            ("What kind of fish is Nemo?", "Clownfish", ["Goldfish", "Tuna", "Angelfish"]),
            ("Who lives in a pineapple under the sea?", "SpongeBob", ["Patrick", "Squidward", "Mr. Krabs"]),
            ("What is the name of the toy cowboy in Toy Story?", "Woody", ["Buzz", "Jessie", "Rex"]),
        ],
        "medium": [
            ("What wizard school does Harry Potter attend?", "Hogwarts", ["Durmstrang", "Beauxbatons", "Ilvermorny"]),
            ("What is the name of Thor's hammer?", "Mjolnir", ["Stormbreaker", "Gungnir", "Excalibur"]),
            ("What sitcom features the coffee shop Central Perk?", "Friends", ["Seinfeld", "How I Met Your Mother", "The Office"]),
            ("What is the name of the lion cub hero in The Lion King?", "Simba", ["Mufasa", "Scar", "Nala"]),
            ("What planet is Superman from?", "Krypton", ["Mars", "Vulcan", "Tatooine"]),
        ],
        "hard": [
            ("What film won the first ever Academy Award for Best Picture?", "Wings", ["Sunrise", "Metropolis", "The Jazz Singer"]),
            ("In Stranger Things, what is the name of the parallel dimension?", "The Upside Down", ["The Void", "The Nether", "The Shadow Realm"]),
            ("Who directed Jurassic Park?", "Steven Spielberg", ["James Cameron", "George Lucas", "Ridley Scott"]),
            ("What is the highest-grossing film of all time as of 2024?", "Avatar", ["Avengers: Endgame", "Titanic", "Star Wars: The Force Awakens"]),
            ("In Breaking Bad, what is Walter White's alias?", "Heisenberg", ["Scarface", "The Cook", "Pinkman"]),
        ],
        "extreme": [
            ("What was the first feature-length animated film by Disney?", "Snow White and the Seven Dwarfs", ["Pinocchio", "Fantasia", "Bambi"]),
            ("In The Matrix, what color pill does Neo take?", "Red", ["Blue", "Green", "White"]),
            ("What is the name of the hotel in The Shining?", "The Overlook Hotel", ["The Stanley", "Bates Motel", "The Grand Budapest"]),
            ("What 1994 film features the line 'Life is like a box of chocolates'?", "Forrest Gump", ["Pulp Fiction", "The Lion King", "Speed"]),
            ("Who played Jack Sparrow in Pirates of the Caribbean?", "Johnny Depp", ["Orlando Bloom", "Brad Pitt", "Keanu Reeves"]),
        ],
    },
    "music": {
        "easy": [
            ("How many strings does a standard guitar have?", "6", ["4", "5", "8"]),
            ("What instrument has 88 keys?", "Piano", ["Organ", "Accordion", "Harp"]),
            ("Who is known as the King of Pop?", "Michael Jackson", ["Elvis Presley", "Prince", "Justin Bieber"]),
            ("What instrument do you hit with sticks in a rock band?", "Drums", ["Bass", "Guitar", "Keyboard"]),
            ("Who sang 'Shake It Off'?", "Taylor Swift", ["Katy Perry", "Ariana Grande", "Selena Gomez"]),
        ],
        "medium": [
            ("Who is known as the King of Rock and Roll?", "Elvis Presley", ["Chuck Berry", "Little Richard", "Johnny Cash"]),
            ("What band sang 'Bohemian Rhapsody'?", "Queen", ["The Beatles", "Led Zeppelin", "ABBA"]),
            ("What K-pop group's fans are called ARMY?", "BTS", ["BLACKPINK", "EXO", "TWICE"]),
            ("What city were The Beatles from?", "Liverpool", ["London", "Manchester", "Dublin"]),
            ("What singer is known as Queen B?", "Beyonce", ["Rihanna", "Britney Spears", "Billie Eilish"]),
        ],
        "hard": [
            ("What composer wrote the Moonlight Sonata while losing his hearing?", "Beethoven", ["Mozart", "Bach", "Chopin"]),
            ("What is the best-selling album of all time?", "Thriller", ["Back in Black", "The Dark Side of the Moon", "Rumours"]),
            ("How many keys are white on a standard piano?", "52", ["36", "44", "60"]),
            ("What rapper's real name is Marshall Mathers?", "Eminem", ["Drake", "Jay-Z", "Kanye West"]),
            ("What Italian word means to play softly?", "Piano", ["Forte", "Allegro", "Presto"]),
        ],
        "extreme": [
            ("What composer wrote The Four Seasons?", "Vivaldi", ["Handel", "Haydn", "Bach"]),
            ("What was Freddie Mercury's birth name?", "Farrokh Bulsara", ["Frederick Mercer", "Fred Bulsar", "Farid Merkury"]),
            ("How many symphonies did Beethoven complete?", "9", ["5", "7", "12"]),
            ("What instrument did jazz legend Miles Davis play?", "Trumpet", ["Saxophone", "Trombone", "Piano"]),
            ("What 1969 festival happened on a dairy farm in New York?", "Woodstock", ["Coachella", "Lollapalooza", "Monterey Pop"]),
        ],
    },
    "games": {
        "easy": [
            ("What is the name of Mario's brother?", "Luigi", ["Wario", "Toad", "Yoshi"]),
            ("In Minecraft, what green creature explodes?", "Creeper", ["Zombie", "Enderman", "Slime"]),
            ("What color is Sonic the Hedgehog?", "Blue", ["Red", "Green", "Yellow"]),
            ("What is the electric yellow Pokemon that follows Ash?", "Pikachu", ["Raichu", "Jigglypuff", "Pichu"]),
            ("What game has the battle bus and a shrinking storm?", "Fortnite", ["PUBG", "Apex Legends", "Warzone"]),
        ],
        "medium": [
            ("What is the princess's name in The Legend of Zelda?", "Zelda", ["Peach", "Daisy", "Rosalina"]),
            ("What company makes the PlayStation?", "Sony", ["Microsoft", "Nintendo", "Sega"]),
            ("In Among Us, what are the bad players called?", "Impostors", ["Traitors", "Spies", "Murderers"]),
            ("What block game was created by Alexey Pajitnov?", "Tetris", ["Bejeweled", "Columns", "Dr. Mario"]),
            ("What is the name of the hero in The Legend of Zelda?", "Link", ["Zelda", "Ganon", "Navi"]),
        ],
        "hard": [
            ("What is the best-selling video game of all time?", "Minecraft", ["Tetris", "GTA V", "Wii Sports"]),
            ("What year was the original Nintendo Switch released?", "2017", ["2015", "2016", "2018"]),
            ("In Pokemon, what type is super effective against Water?", "Grass", ["Fire", "Rock", "Ground"]),
            ("What studio made The Last of Us?", "Naughty Dog", ["Insomniac", "Santa Monica", "Bungie"]),
            ("What is the name of the main character in Halo?", "Master Chief", ["Cortana", "Marcus Fenix", "Doomguy"]),
        ],
        "extreme": [
            ("What was Mario originally called in Donkey Kong?", "Jumpman", ["Mr. Video", "Plumber", "Mario Mario"]),
            ("What was Sega's last home console?", "Dreamcast", ["Saturn", "Genesis", "Game Gear"]),
            ("What is the highest possible score in a perfect game of Pac-Man?", "3333360", ["999990", "1000000", "2560000"]),
            ("In what year was the first Pokemon game released in Japan?", "1996", ["1995", "1998", "1999"]),
            ("What 1972 arcade game by Atari was a table tennis game?", "Pong", ["Breakout", "Asteroids", "Tennis for Two"]),
        ],
    },
}


def _load_more():
    import json
    from pathlib import Path
    more = json.loads((Path(__file__).parent / "data" / "trivia_more.json").read_text())
    for cat, levels in more.items():
        for lvl, items in levels.items():
            have = {q for q, *_ in CAT_BANK[cat].setdefault(lvl, [])}
            CAT_BANK[cat][lvl] += [(q, a, list(w)) for q, a, w in items if q not in have]


_load_more()
