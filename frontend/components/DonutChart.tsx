"use client";

import React from "react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from "recharts";

interface DataPoint {
    name: string;
    value: number;
    [key: string]: any;
}

interface DonutChartProps {
    data: DataPoint[];
    title: string;
    colors?: string[];
}

const DEFAULT_COLORS = ["#6366f1", "#8b5cf6", "#ec4899", "#f59e0b", "#10b981", "#3b82f6"];

export const DonutChart: React.FC<DonutChartProps> = ({ data, title, colors = DEFAULT_COLORS }) => {
    // Sort data to show largest slices first
    const sortedData = [...data].sort((a, b) => b.value - a.value);

    // Format values for display (e.g. 1.2k instead of 1200)
    const formatValue = (val: number) => {
        if (val >= 1000000) return `${(val / 1000000).toFixed(1)}M`;
        if (val >= 1000) return `${(val / 1000).toFixed(1)}k`;
        return val.toFixed(0);
    };

    return (
        <div className="h-full flex flex-col">
            <h3 className="text-sm font-semibold text-slate-500 mb-4 uppercase tracking-wider">{title}</h3>
            <div className="flex-1 min-h-[250px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                        <Pie
                            data={sortedData}
                            cx="50%"
                            cy="50%"
                            innerRadius={60}
                            outerRadius={80}
                            paddingAngle={5}
                            dataKey="value"
                        >
                            {sortedData.map((entry, index) => (
                                <Cell key={`cell-${index}`} fill={colors[index % colors.length]} stroke="none" />
                            ))}
                        </Pie>
                        <Tooltip
                            formatter={(value: any) => [`${Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 })} kgCO2e`, "Value"]}
                            contentStyle={{
                                backgroundColor: "#1e293b",
                                border: "none",
                                borderRadius: "12px",
                                color: "#f8fafc",
                                fontSize: "12px"
                            }}
                            itemStyle={{ color: "#f8fafc" }}
                        />
                        <Legend
                            verticalAlign="bottom"
                            align="center"
                            iconType="circle"
                            wrapperStyle={{ fontSize: "11px", paddingTop: "20px" }}
                        />
                    </PieChart>
                </ResponsiveContainer>
            </div>
        </div>
    );
};
