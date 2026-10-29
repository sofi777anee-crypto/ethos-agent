package com.ethos.mobile.bridge

import org.junit.Assert.assertEquals
import org.junit.Test

class EthosChatClientTest {
    @Test
    fun convertsHttpsToWssAndTrimsTrailingSlash() {
        assertEquals(
            "wss://chat.example.test/api/chat/events",
            mobileChatWebSocketUrl("https://chat.example.test/"),
        )
    }

    @Test
    fun convertsHttpToWsAndPreservesReverseProxyPrefix() {
        assertEquals(
            "ws://chat.example.test/ethos/api/chat/events",
            mobileChatWebSocketUrl("http://chat.example.test/ethos/"),
        )
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsUrlsWithoutHttpScheme() {
        mobileChatWebSocketUrl("chat.example.test")
    }
}
