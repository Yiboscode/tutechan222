// Display fields selected from current approved catalog rows.
const snapshot = [
  {
    "id": "p_e0e5ec0af0f74698946deed00b5167d1",
    "name": "澧沄天然山泉水 18.9L",
    "category": "桶装水",
    "kind": "water",
    "price": 2000,
    "stock": 199,
    "image": "/static/liyun/water-refill-display.jpg",
    "description": "张家界社区订水。送水范围以所选社区及门店为准。",
    "specs": [
      {
        "id": "standard",
        "name": "18.9L × 1桶",
        "price": 2000,
        "stock": 199
      }
    ],
    "sales": 1,
    "createdAt": 1795616389,
    "cityId": "city_a1318ff15957456cb71d5c994b40a115",
    "merchantId": "mer_2b22b635a25b4997a08ca6bdab6f2b73",
    "demo": false
  },
  {
    "id": "p_34489ee42a864a0cbd199363f9ba8db5",
    "name": "武陵百花蜂蜜",
    "category": "特产",
    "kind": "goods",
    "price": 12800,
    "stock": 99,
    "image": "/static/liyun/honey-bottle-display.jpg",
    "description": "武陵山区百花蜜，清甜花香，适合早餐佐食与温水冲饮。",
    "specs": [
      {
        "id": "standard",
        "name": "标准装",
        "price": 12800,
        "stock": 99
      }
    ],
    "sales": 1,
    "createdAt": 1793541111,
    "cityId": "city_a1318ff15957456cb71d5c994b40a115",
    "merchantId": "mer_4e8fcdfef8184c90b282baba6df4c09f",
    "demo": false
  }
];

export const locations = {
  "cities": [
    {
      "id": "city_c71e907475c94689b6fbfac0be7eb2af",
      "name": "模拟城市 1"
    },
    {
      "id": "city_41131cba941047e5be4046e644611178",
      "name": "模拟城市 2"
    },
    {
      "id": "city_a1318ff15957456cb71d5c994b40a115",
      "name": "张家界"
    }
  ],
  "communities": [
    {
      "id": "com_23d95bc9d77f431e985087c78faa1c32",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "name": "永定模拟社区"
    },
    {
      "id": "com_2b4d4416bb5f4564b4ff2f241cfc6c76",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "name": "武陵源模拟社区"
    },
    {
      "id": "com_c1bce55620ea47b3a3792e4f12eca245",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "name": "城区模拟社区"
    },
    {
      "id": "com_c8465c792b1a4c10a8404a20f3be959b",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "name": "开发示例社区"
    },
    {
      "id": "com_b61485df94af409f90d07f2444438570",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "name": "测试小区"
    }
  ],
  "stores": [
    {
      "id": "st_464a5fd8ddfc4fd1af9a926534b0874a",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "communityId": "com_23d95bc9d77f431e985087c78faa1c32",
      "name": "澧沄社区送水点 1"
    },
    {
      "id": "st_b47c6ec39ce34bf1813f227260a156b9",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "communityId": "com_2b4d4416bb5f4564b4ff2f241cfc6c76",
      "name": "澧沄社区送水点 2"
    },
    {
      "id": "st_6a1d72b8427c486a9f90985d9b6f70ee",
      "cityId": "city_a1318ff15957456cb71d5c994b40a115",
      "communityId": "com_c8465c792b1a4c10a8404a20f3be959b",
      "name": "澧沄社区送水点 3"
    }
  ]
};

const media = '/static/liyun/';
const gallery = media + 'gallery/';
const barrelReviews = [
  '送到家后检查过包装，桶盖密封完好。',
  '选了十桶套餐，配送前联系确认了时间。',
  '家里用的抽水器可以配这个桶口。',
  '会议室饮用方便，一次备齐了几天用量。',
  '下单后能看到送货进度，取水也方便。',
  '桶身大小合适，收到后放在饮水区。',
  '提前约了送水时段，门店按时送到。',
  '客服帮忙确认了配送范围和桶装规格。',
].map((content, index) => ({
  author: `模拟顾客 ${index + 1}`, content, rating: 5, at: 1796688000000 - index * 86400000,
}));
const examples = [
  { id: 'bottle-520', name: '波浪森林 · 520mL 瓶装水', category: '瓶装水', volumeMl: 520, pack: [
    ['单箱装', 6000, 48, 7200], ['三箱装', 15840, 20, 21600], ['五箱装', 26400, 16, 36000],
    ['十箱装', 52800, 12, 72000],
  ] },
  { id: 'bottle-330', name: '波浪森林 · 330mL 瓶装水', category: '瓶装水', volumeMl: 330, pack: [
    ['单箱装', 4500, 60, 4800], ['三箱装', 12960, 20, 14400], ['五箱装', 21600, 18, 24000], ['十箱装', 43200, 12, 48000],
  ] },
  { id: 'bottle-500', name: '我在张家界 · 500mL 瓶装水', category: '瓶装水', volumeMl: 500, pack: [
    ['单箱装', 4800, 34], ['三箱装', 13440, 17], ['五件组合', 21600, 13, 24000], ['十件组合', 43200, 8, 48000],
  ] },
  { id: 'barrel-4', name: '4L 一次性桶装水', category: '桶装水', volumeMl: 4000, pack: [
    ['3件·每件4桶', 15000, 64, 18000], ['5件·每件4桶', 25000, 24, 30000], ['10件·每件4桶', 50000, 12, 60000],
  ] },
  { id: 'barrel-125', name: '12.5L 一次性桶装水', category: '桶装水', volumeMl: 12500, pack: [
    ['1桶', 1390, 95], ['10桶套餐', 21800, 24, 26000],
  ] },
  { id: 'barrel-150', name: '15L 一次性桶装水', category: '桶装水', volumeMl: 15000, pack: [
    ['1桶', 1590, 72], ['10桶套餐', 25000, 29, 30000],
  ] },
  { id: 'berry-tea', name: '张家界高山莓茶', category: '特产', file: 'tea-product.jpg', pack: [
    ['50g', 6800, 26], ['100g', 11800, 22],
  ] },
  { id: 'card-125-60', name: '12.5L 60桶电子水卡', category: '电子水卡', volumeMl: 12500, pack: [['60桶', 130000, 30]] },
  { id: 'card-125-100', name: '12.5L 100桶电子水卡', category: '电子水卡', volumeMl: 12500, pack: [['100桶', 215000, 30]] },
  { id: 'card-150-60', name: '15L 60桶电子水卡', category: '电子水卡', volumeMl: 15000, pack: [['60桶', 150000, 30]] },
  { id: 'card-150-120', name: '15L 120桶电子水卡', category: '电子水卡', volumeMl: 15000, pack: [['120桶', 299900, 30]] },
  {
    id: 'specialty-green-tea',
    name: '山野茶饮 · 高山绿茶',
    category: '特产',
    file: 'specialty/green-tea.jpg',
    description: '绿茶散茶可按净重选购，提供多种包装。图片为绿茶示意。',
    pack: [['60g × 1罐', 4900, 36], ['60g × 2罐', 8900, 18]],
  },
  {
    id: 'specialty-mountain-honey',
    name: '山花土蜂蜜',
    category: '特产',
    file: 'honey-bottle-display.jpg',
    description: '罐装蜂蜜可选 250 g 或 500 g。图片为包装示意。',
    pack: [['250g × 1罐', 5900, 40], ['500g × 1罐', 9900, 25]],
  },
  {
    id: 'specialty-tujia-bacon',
    name: '土家风味腊味 · 五花腊肉',
    category: '特产',
    file: 'specialty/tujia-bacon.jpg',
    description: '五花腊肉可选单袋装或组合装。图片为腊味示意。',
    pack: [['400g × 1袋', 6900, 24], ['400g × 2袋', 12800, 12]],
  },
  {
    id: 'specialty-dried-shiitake',
    name: '山珍干货 · 干香菇',
    category: '特产',
    file: 'specialty/dried-shiitake.jpg',
    description: '干香菇提供多种袋装规格。图片为干香菇示意。',
    pack: [['150g × 1袋', 3600, 38], ['150g × 2袋', 6500, 20]],
  },
];

export const products = [
  ...snapshot.map((item) => ({
    ...item,
    images: [item.image],
    filterType: 'physical',
    ...(item.kind === 'water' ? { volumeMl: 18900 } : {}),
  })),
  ...examples.map(({ id, name, category, pack, file, volumeMl, description }, index) => {
    const image = media + (file || (category === '瓶装水' ? 'bottle.jpg' : 'water-refill-display.jpg'));
    const images = [image];
    if (category !== '特产') {
      images.push(gallery + 'stream.jpg', gallery + 'table-water.jpg');
    } else if (id === 'berry-tea') {
      images.push(media + 'peaks.jpg');
    }
    return {
      id, name, category, image,
      images,
      ...(volumeMl ? { volumeMl } : {}),
      ...(id === 'barrel-150' ? { reviews: barrelReviews } : {}),
      filterType: category === '电子水卡' ? 'electronic' : 'physical',
      kind: category === '电子水卡' ? 'water_card' : category === '桶装水' ? 'water' : 'goods',
      price: pack[0][1],
      stock: pack[0][2],
      originalPrice: pack[0][3] || 0,
      specs: pack.map(([label, price, stock, originalPrice], number) => ({
        id: String(number + 1), name: label, price, stock, originalPrice: originalPrice || 0,
      })),
      description: description || (category === '电子水卡'
        ? '可在水票水卡页体验电子水卡的购买和兑换。'
        : '可体验模拟选购、配送和售后。'),
      sales: 32 - index * 2,
      createdAt: 1796601600 - index * 86400,
      demo: true,
    };
  }),
];

export const categories = [...new Set(products.map((product) => product.category))];
export const banners = [
  { image: media + 'peaks.jpg', title: '张家界山水好物', subtitle: '澧沄臻品 · 地方特产直达' },
  { image: media + 'spring.jpg', title: '一泓山泉 送到社区', subtitle: '水速送 · 附近门店配送' },
  { image: media + 'forest.jpg', title: '探秘水源', subtitle: '沿着澧水走进山林' },
];
export const waterSource = {
  poster: media + 'forest.jpg',
  video: media + 'water-source.mp4',
  title: '探秘天源森泉',
  description: '播放本项目水源宣传片节选，查看源头水源、取水及品质管理场景。',
  stories: [
    { image: gallery + 'ridge.jpg', title: '源头山林', description: '沿着澧水走进张家界的山林水系。' },
    { image: gallery + 'stream.jpg', title: '山涧水流', description: '欣赏项目宣传片中的水源地实景。' },
    { image: gallery + 'spring-intake.jpg', title: '走近取水场景', description: '从现场画面了解水源与取水。' },
    { image: gallery + 'bottling.jpg', title: '灌装与品控', description: '从项目记录了解巡检、灌装及包装。' },
    { image: gallery + 'table-water.jpg', title: '饮水与生活', description: '日常饮用、居家泡茶及办公室饮水。' },
  ],
};
