package dev.carbonpanel.data

import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.nullable
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.json.JsonDecoder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.longOrNull

private val nullableLongSerializer = Long.serializer().nullable

/** A bad optional SMART counter should never prevent loading the disk list. */
internal object SmartCounterSerializer : KSerializer<Long?> by nullableLongSerializer {
    override fun deserialize(decoder: Decoder): Long? {
        val value = if (decoder is JsonDecoder) {
            (decoder.decodeJsonElement() as? JsonPrimitive)?.longOrNull
        } else {
            nullableLongSerializer.deserialize(decoder)
        }
        return value?.takeIf { it >= 0 }
    }
}

internal object SmartPowerOnHoursSerializer : KSerializer<Long?> by SmartCounterSerializer {
    override fun deserialize(decoder: Decoder): Long? =
        SmartCounterSerializer.deserialize(decoder)?.takeIf { it <= 0xFF_FFFFL }
}
