package com.lingshu.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.lingshu.api.ApiClient
import com.lingshu.data.PreferencesManager
import com.lingshu.repository.LingshuRepository
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

class PairingViewModel(
    private val repository: LingshuRepository,
    private val prefsManager: PreferencesManager
) : ViewModel() {

    private val _uiState = MutableStateFlow<PairingUiState>(PairingUiState.Idle)
    val uiState: StateFlow<PairingUiState> = _uiState

    init {
        if (prefsManager.isPaired) {
            ApiClient.setBaseUrl(prefsManager.host, prefsManager.port)
            ApiClient.setToken(prefsManager.deviceToken)
        }
    }

    fun pair(host: String, port: String, inviteCode: String, deviceName: String) {
        viewModelScope.launch {
            _uiState.value = PairingUiState.Loading

            val portInt = port.toIntOrNull()
            if (portInt == null || portInt !in 1..65535) {
                _uiState.value = PairingUiState.Error("端口号无效")
                return@launch
            }

            if (inviteCode.isBlank() || inviteCode.length < 4) {
                _uiState.value = PairingUiState.Error("邀请码格式错误")
                return@launch
            }

            val result = repository.pair(
                host = host.trim(),
                port = portInt,
                inviteCode = inviteCode.trim().uppercase(),
                deviceName = deviceName.trim().ifBlank { "Android 手机" }
            )

            result.onSuccess { response ->
                prefsManager.host = host.trim()
                prefsManager.port = portInt
                prefsManager.deviceToken = response.token
                prefsManager.deviceId = response.deviceId
                prefsManager.deviceName = response.name

                ApiClient.setBaseUrl(host.trim(), portInt)
                ApiClient.setToken(response.token)

                _uiState.value = PairingUiState.Success(response.name)
            }.onFailure { error ->
                _uiState.value = PairingUiState.Error(
                    formatPairingFailure(host.trim(), portInt, error.message)
                )
            }
        }
    }

    fun clearPairing() {
        prefsManager.clearPairing()
        ApiClient.setToken(null)
        _uiState.value = PairingUiState.Idle
    }

    class Factory(
        private val repository: LingshuRepository,
        private val prefsManager: PreferencesManager
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T {
            return PairingViewModel(repository, prefsManager) as T
        }
    }

    companion object {
        /** 将超时 / 拒连等网络错误转成可操作提示（公司网 VLAN 隔离等）。 */
        fun formatPairingFailure(host: String, port: Int, raw: String?): String {
            val msg = (raw ?: "").trim()
            if (msg.isEmpty()) return "配对失败"
            val lower = msg.lowercase()
            val looksLikeConnectFail =
                "timeout" in lower ||
                    "timed out" in lower ||
                    "failed to connect" in lower ||
                    "connection refused" in lower ||
                    "unable to resolve" in lower ||
                    "unknown host" in lower ||
                    "network is unreachable" in lower ||
                    "no route to host" in lower ||
                    "connectexception" in lower ||
                    "sockettimeoutexception" in lower
            return if (looksLikeConnectFail) {
                "无法连接到 $host:$port，若在公司网络请改用 USB + 127.0.0.1"
            } else {
                msg
            }
        }
    }
}

sealed class PairingUiState {
    object Idle : PairingUiState()
    object Loading : PairingUiState()
    data class Success(val deviceName: String) : PairingUiState()
    data class Error(val message: String) : PairingUiState()
}
