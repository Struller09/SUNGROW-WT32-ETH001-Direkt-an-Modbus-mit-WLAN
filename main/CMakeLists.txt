idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES esp_netif esp_eth esp_wifi esp_event esp_http_server
                  app_update nvs_flash mbedtls lwip esp_timer esp_system
                  driver log
)
