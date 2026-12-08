

export interface AdCreative {
    kicker: string;
    title: string;
    text: string;
    tone: "blue" | "violet" | "teal";
    
    url: string;
    image: string;
    
    reportedBy: string;
}

export function getRandomAds(count: number): AdCreative[] {
    const shuffled = [...generatedAds];

    // Fisher-Yates shuffle
    for (let i = shuffled.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));

        [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }

    return shuffled.slice(0, Math.max(0, Math.min(count, shuffled.length)));
}

const generatedAds: AdCreative[] = [
    {
        kicker: "Business",
        title: "Bloom & Blossom",
        text: "Beautiful blooms, thoughtfully arranged to brighten every moment.",
        tone: "violet",
        reportedBy: "Unsplash, Lawrence Chismorie",
        url: "https://unsplash.com/photos/woman-walking-past-stockholm-flower-stall-LJe56-IV7-Q",
        image: "https://images.unsplash.com/photo-1796487054881-038e3b53300d?q=80&w=689&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        kicker: "Business",
        title: "Citrus Sunset Whiskey",
        text: "Refreshing orange flavour with a bright, zesty twist.",
        tone: "violet",
        reportedBy: "Unsplash, Keithen Schwahn",
        url: "https://unsplash.com/photos/whiskey-bottles-on-illuminated-glass-shelves-rvWGjkIbI04",
        image: "https://images.unsplash.com/photo-1794436033355-8e008028558e?q=80&w=685&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxM jA3fDA%3D",
    },
    {
        kicker: "Travel",
        title: "Nordic Coastal Escape",
        text: "Discover charming villages along Norway’s breathtaking rocky coastline.",
        tone: "teal",
        reportedBy: "Unsplash, Daniel Seßler",
        url: "https://unsplash.com/photos/a-scenic-view-of-a-small-village-on-a-rocky-shore-G0wK4MO310M",
        image: "https://images.unsplash.com/photo-1724271361813-1a0187001153?q=80&w=687&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        kicker: "Travel",
        title: "Tropical Paradise Getaway",
        text: "Relax by crystal-clear waters and soak up the sunshine.",
        tone: "teal",
        reportedBy: "Unsplash, Hanna Lazar",
        url: "https://unsplash.com/photos/beach-cafe-with-tables-and-chairs-iQxzR4DT0gk",
        image: "https://images.unsplash.com/photo-1794064594734-c87faaee9f5c?q=80&w=687&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        kicker: "Travel",
        title: "Sakura Dreams Japan",
        text: "Experience Japan’s beauty beneath enchanting cherry blossoms.",
        tone: "teal",
        reportedBy: "Unsplash, Spenser Sembrat",
        url: "https://unsplash.com/photos/person-rides-bicycle-past-blooming-cherry-trees-O8kWMIk0HJI",
        image: "https://images.unsplash.com/photo-1775572273026-ab2c6f076fe9?q=80&w=687&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxM jA3fDA%3D",
    },
    {
        kicker: "Business",
        title: "Fresh Greens",
        text: "Enjoy crisp, vibrant salads made with fresh ingredients.",
        tone: "violet",
        reportedBy: "Unsplash, Anh Nguyen",
        url: "https://unsplash.com/photos/vegetable-and-meat-on-bowl-kcA-c3f_3FE",
        image: "https://images.unsplash.com/photo-1546069901-ba9599a7e63c?q=80&w=880&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
    },
    {
        kicker: "Business",
        title: "Berry Bliss",
        text: "Fresh kiwis and juicy blueberries in every bite.",
        tone: "violet",
        reportedBy: "Unsplash, Tangerine Newt",
        url: "https://unsplash.com/photos/kiwi-slices-and-blueberries-floating-a9rxefN9vgY",
        image: "https://images.unsplash.com/photo-1618897996318-5a901fa6ca71?q=80&w=764&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxM jA3fDA%3D",
    },
    {
        kicker: "Technology",
        title: "RoboServe",
        text: "Smart robotic service, delivering convenience with every interaction.",
        tone: "blue",
        reportedBy: "Unsplash, Alex Knight",
        url: "https://unsplash.com/photos/white-robot-near-brown-wall-2EJCSULRwC8",
        image: "https://images.unsplash.com/photo-1485827404703-89b55fcc595e?q=80&w=1170&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxM jA3fDA%3D",
    },
    {
        kicker: "Technology",
        title: "CodeCraft Pro",
        text: "Powerful performance for coding, building, and creating without limits.",
        tone: "blue",
        reportedBy: "Unsplash, Pakata Goh",
        url: "https://unsplash.com/photos/turned-on-laptop-computer-RDolnHtjVCY",
        image: "https://images.unsplash.com/photo-1577375729152-4c8b5fcda381?q=80&w=880&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxM jA3fDA%3D",
    },
    {
        kicker: "Technology",
        title: "Vision Beyond",
        text: "Explore immersive virtual worlds through next-generation VR technology.",
        tone: "blue",
        reportedBy: "Unsplash, Uriel Soberanes",
        url: "https://unsplash.com/photos/man-wearing-sony-playstation-vr-MxVkWPiJALs",
        image: "https://images.unsplash.com/photo-1535223289827-42f1e9919769?q=80&w=687&auto=format&fit=crop&ixlib=rb-4.1.0&ixid=NHwxM jA3fDA%3D",
    },
];