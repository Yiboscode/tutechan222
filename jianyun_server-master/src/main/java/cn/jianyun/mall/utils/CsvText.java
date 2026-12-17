package cn.jianyun.mall.utils;

import java.util.Objects;

public final class CsvText {
    private CsvText() {}

    public static void row(StringBuilder csv, Object... cells) {
        for (int index = 0; index < cells.length; index++) {
            if (index > 0) csv.append(',');
            String value = Objects.toString(cells[index], "");
            if (value.indexOf(',') >= 0 || value.indexOf('"') >= 0 || value.indexOf('\r') >= 0 || value.indexOf('\n') >= 0) {
                csv.append('"').append(value.replace("\"", "\"\"")).append('"');
            } else {
                csv.append(value);
            }
        }
        csv.append("\r\n");
    }

    public static String safeCell(String value) {
        return safeCell(value, "=+-@");
    }

    public static String safeCell(String value, String formulaPrefixes) {
        String trimmed = value.stripLeading();
        return value.startsWith("\t") || value.startsWith("\r") || value.startsWith("\n")
                || !trimmed.isEmpty() && formulaPrefixes.indexOf(trimmed.charAt(0)) >= 0 ? "'" + value : value;
    }
}
