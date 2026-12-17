package cn.jianyun.mall.utils;

import com.fasterxml.jackson.core.JsonGenerator;
import com.fasterxml.jackson.core.util.DefaultPrettyPrinter;

import java.io.IOException;

// Keep the original Python JSON separators for hashes already persisted in MySQL.
public final class PythonJsonPrinter extends DefaultPrettyPrinter {
    private PythonJsonPrinter(PythonJsonPrinter source) {
        super(source);
    }

    public PythonJsonPrinter() {}

    @Override public DefaultPrettyPrinter createInstance() { return new PythonJsonPrinter(this); }
    @Override public void writeStartObject(JsonGenerator generator) throws IOException { generator.writeRaw('{'); }
    @Override public void writeEndObject(JsonGenerator generator, int count) throws IOException { generator.writeRaw('}'); }
    @Override public void writeStartArray(JsonGenerator generator) throws IOException { generator.writeRaw('['); }
    @Override public void writeEndArray(JsonGenerator generator, int count) throws IOException { generator.writeRaw(']'); }
    @Override public void beforeObjectEntries(JsonGenerator generator) {}
    @Override public void beforeArrayValues(JsonGenerator generator) {}
    @Override public void writeObjectFieldValueSeparator(JsonGenerator generator) throws IOException { generator.writeRaw(": "); }
    @Override public void writeObjectEntrySeparator(JsonGenerator generator) throws IOException { generator.writeRaw(", "); }
    @Override public void writeArrayValueSeparator(JsonGenerator generator) throws IOException { generator.writeRaw(", "); }
}
