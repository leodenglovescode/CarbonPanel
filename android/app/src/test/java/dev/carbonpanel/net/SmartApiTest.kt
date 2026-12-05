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

    private fun api(status: Int, body: String): Api {
        val mediaType = "application/json".toMediaType()
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            val request = chain.request()
            assertEquals("POST", request.method)
            assertEquals("/api/v1/disks/smart/refresh", request.url.encodedPath)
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
