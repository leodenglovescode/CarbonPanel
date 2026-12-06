package dev.carbonpanel.net

import com.jakewharton.retrofit2.converter.kotlinx.serialization.asConverterFactory
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Retrofit

class SmartApiTest {
    @Test
    fun refreshAcceptsSmartReadingArray() = runBlocking {
        api(200, """[{"device":"/dev/sda","health":"PASSED","error":null}]""").refreshSmart()
    }

    @Test
    fun refreshPreservesHttpError() = runBlocking {
        val error = runCatching {
            api(429, """{"detail":"SMART scan already triggered recently."}""").refreshSmart()
        }.exceptionOrNull() as? HttpException
        assertEquals(429, error?.code())
    }

    @Test
    fun diskListSurvivesOversizedSmartCountersFromAnOlderServer() = runBlocking {
        val disks = api(
            200,
            """[
                {"device":"/dev/sda","smart":{"power_on_hours":162740605816220,"reallocated_sectors":3000000000,
                    "pending_sectors":18446744073709551615,"uncorrectable_errors":null}},
                {"device":"/dev/sdb","smart":{"power_on_hours":3484,"pending_sectors":0}}
            ]""",
            method = "GET",
            path = "/api/v1/disks",
        ).disks()

        assertEquals(listOf("/dev/sda", "/dev/sdb"), disks.map { it.device })
        val legacy = requireNotNull(disks[0].smart)
        assertNull(legacy.power_on_hours)
        assertEquals(3_000_000_000L, legacy.reallocated_sectors)
        assertNull(legacy.pending_sectors)
        assertNull(legacy.uncorrectable_errors)
        val normalized = requireNotNull(disks[1].smart)
        assertEquals(3484L, normalized.power_on_hours)
        assertEquals(0L, normalized.pending_sectors)
    }

    private fun api(
        status: Int,
        body: String,
        method: String = "POST",
        path: String = "/api/v1/disks/smart/refresh",
    ): Api {
        val mediaType = "application/json".toMediaType()
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals(method, request.method)
            assertEquals(path, request.url.encodedPath)
            Response.Builder()
                .request(request)
                .protocol(Protocol.HTTP_1_1)
                .code(status)
                .message("SMART")
                .body(body.toResponseBody(mediaType))
                .build()
        }.build()
        return Retrofit.Builder()
            .baseUrl("https://panel.example/")
            .client(client)
            .addConverterFactory(Json.asConverterFactory(mediaType))
            .build()
            .create(Api::class.java)
    }
}
