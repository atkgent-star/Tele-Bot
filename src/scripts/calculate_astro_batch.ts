import { QimenEngine } from '../../../Vanly/src/engines/qimen/qimen-engine';
import { ZiweiEngine } from '../../../Vanly/src/engines/ziweiEngine';
import * as fs from 'fs';

interface BatchInputItem {
    date: string;
    region: string;
    datetimeStr: string;
}

const GAN_MAP: Record<string, string> = {
    '甲': 'Giáp', '乙': 'Ất', '丙': 'Bính', '丁': 'Đinh', '戊': 'Mậu', 
    '己': 'Kỷ', '庚': 'Canh', '辛': 'Tân', '壬': 'Nhâm', '癸': 'Quý'
};
const ZHI_MAP: Record<string, string> = {
    '子': 'Tý', '丑': 'Sửu', '寅': 'Dần', 'Mão': 'Mão', '卯': 'Mão', '辰': 'Thìn', 
    '巳': 'Tỵ', '午': 'Ngọ', '未': 'Mùi', '申': 'Thân', '酉': 'Dậu', 
    '戌': 'Tuất', '亥': 'Hợi'
};

const translatePillar = (pillar: string) => {
    if (!pillar || pillar.length < 2) return { stem: "", branch: "" };
    const stem = GAN_MAP[pillar[0]] || pillar[0];
    const branch = ZHI_MAP[pillar[1]] || pillar[1];
    return { stem, branch };
};

const MEN_MAP: Record<string, string> = {
    '休门': 'Hưu Môn', '生门': 'Sinh Môn', '伤门': 'Thương Môn',
    '杜门': 'Đỗ Môn', '景门': 'Cảnh Môn', '死门': 'Tử Môn',
    '惊门': 'Kinh Môn', '开门': 'Khai Môn'
};
const XING_MAP: Record<string, string> = {
    '天蓬': 'Thiên Bồng', '天任': 'Thiên Nhậm', '天冲': 'Thiên Xung',
    '天辅': 'Thiên Phụ', '天英': 'Thiên Anh', '天芮': 'Thiên Nhuế',
    '天禽': 'Thiên Cầm', '天柱': 'Thiên Trụ', '天心': 'Thiên Tâm'
};

async function main() {
    try {
        let inputData = "";
        const filePath = process.argv[2];
        if (filePath && fs.existsSync(filePath)) {
            inputData = fs.readFileSync(filePath, 'utf-8');
        } else {
            inputData = fs.readFileSync(0, 'utf-8');
        }
        
        const items: BatchInputItem[] = JSON.parse(inputData);
        const results: any[] = [];

        const engine = new QimenEngine();
        const ziweiEngine = new ZiweiEngine();

        for (const item of items) {
            const dt = new Date(item.datetimeStr);
            if (isNaN(dt.getTime())) {
                results.push({
                    date: item.date,
                    region: item.region,
                    success: false,
                    error: "Invalid date"
                });
                continue;
            }

            const year = dt.getFullYear();
            const month = dt.getMonth() + 1;
            const day = dt.getDate();
            const hour = dt.getHours();
            const minute = dt.getMinutes();

            const chartResult = await engine.generateChart({ year, month, day, hour, minute }, 'male');
            const ziweiResult = await ziweiEngine.generateChart({ year, month, day, hour, minute, isLunar: false } as any, 'male');
            
            if (chartResult.success && chartResult.data) {
                const chart = chartResult.data;
                const siZhu = chart.siZhu;
                const day_detail = translatePillar(siZhu.day);
                const hour_detail = translatePillar(siZhu.hour);

                const rawZhiShi = chart.zhiShiMen;
                const rawZhiFu = chart.zhiFuXing;
                const zhiShi = MEN_MAP[rawZhiShi] || rawZhiShi;
                const zhiFu = XING_MAP[rawZhiFu] || rawZhiFu;

                results.push({
                    date: item.date,
                    region: item.region,
                    success: true,
                    data: {
                        ...chart,
                        zhiShi,
                        zhiFu,
                        siZhu: {
                            ...siZhu,
                            day_detail,
                            hour_detail
                        },
                        ziwei: (ziweiResult.success && ziweiResult.data) ? ziweiResult.data.chart : null
                    }
                });
            } else {
                results.push({
                    date: item.date,
                    region: item.region,
                    success: false,
                    error: chartResult.error || "Failed to generate chart"
                });
            }
        }

        console.log(JSON.stringify(results));
    } catch (e: any) {
        console.error(JSON.stringify({ error: e.message }));
        process.exit(1);
    }
}

main();
