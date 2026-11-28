# Функциональное тестирование «ЖД Компас»

Состояние на 28.11.2026. Автотесты: 242 модульных и интеграционных (`pytest`) + 10 сценариев в браузере (`pytest -m e2e`), все проходят. Покрытие кода тестами — 94%, модуль сбора данных — около 97%. Тесты запускаются автоматически при каждой отправке кода в репозиторий (GitHub Actions); сборка не проходит, если покрытие ниже 85%.

Как проверяется: **А** — автотест на сохранённых ответах площадок, без сети; **И** — интеграционный тест с базой данных; **Б** — сценарий в настоящем браузере (Playwright, Chromium); **Р** — ручная проверка.

## 1. Сбор данных с площадок

| № | Требование | Как | Тесты | Результат |
|---|---|---|---|---|
| 1.1 | Из ответа площадки извлекаются поезд, время отправления и прибытия, вокзалы, класс вагона, цена, число мест | А | `test_tutu`, `test_onetwotrip`, `test_aviakassa`: `test_regular_day` | Пройден |
| 1.2 | Цены совпадают с тем, что площадка показывает на своём сайте | А, Р | `test_parse_matches_what_the_site_showed` (Туту), протокол сверки 13.4 | Пройден, 98,5% |
| 1.3 | Цена без скидок банковских карт (одинаковые условия для всех площадок) | А | `test_prices_are_without_bank_discount` | Пройден |
| 1.4 | Плацкарт сравнивается без постельного белья у всех площадок | А | `test_platzkart_without_bedding_and_its_markup`, `test_platzkart_bedding_is_taken_out` | Пройден |
| 1.5 | Тариф перевозчика (РЖД) вычисляется и не превышает цену площадки | А, Р | `test_reference_matches_rzd_site` (13 цен с сайта РЖД), `test_seller_price_is_never_below_tariff` | Пройден, 13/13 |
| 1.6 | Время прибытия в другом часовом поясе (Самара, Екатеринбург) не сдвигается | А | `test_arrival_in_samara_keeps_local_offset`, `test_two_day_trip_to_ekaterinburg`, `test_night_train_arrives_next_day` | Пройден |
| 1.7 | Поезд, меняющий номер в пути (357С/358С), считается одним рейсом | А, И | `test_twin_numbers_pair_odd_and_even`, `test_trains_that_change_number_are_kept`, `test_twin_train_numbers_land_in_one_trip` | Пройден |
| 1.8 | Поездки с пересадкой не попадают в выдачу | А | `test_trip_with_transfer_is_skipped` | Пройден |
| 1.9 | День без поездов — пустая выдача, а не ошибка | А | `test_day_without_trains_is_empty_not_an_error`, `test_empty_day`, `test_no_trains_on_date_means_empty_day` | Пройден |
| 1.10 | Изменение формата ответа обнаруживается, а не даёт неверные цены | А | `test_unknown_shape_is_layout_change` (3 площадки), `test_html_instead_of_json_is_layout_change` | Пройден |
| 1.11 | Частичная поломка (один поезд, один класс) теряет только этот фрагмент и оставляет предупреждение | А | `test_degradation` (3 площадки), `test_single_bad_row_is_dropped_with_warning`, `test_unknown_car_class_is_reported` | Пройден |
| 1.12 | Сетевые ошибки повторяются, тайм-ауты ограничены | А | `test_network_error_is_retried`, `test_network_error_gives_up_after_retries`, `test_transport_errors` | Пройден |
| 1.13 | Каждый ответ сохраняется и может быть разобран повторно без запроса к площадке | А | `test_successful_run_keeps_raw_and_can_be_replayed`, `test_replay_prints_offers_and_reference` | Пройден |

## 2. Бережное отношение к площадкам

| № | Требование | Как | Тесты | Результат |
|---|---|---|---|---|
| 2.1 | Пауза между запросами к одной площадке и дневной лимит | А | `test_pause_between_requests`, `test_budget_resets_next_day` | Пройден |
| 2.2 | Фоновый сбор оставляет 20% лимита для пользователей | А | `test_background_runs_leave_budget_for_people` | Пройден |
| 2.3 | Капча или отказ — остановка, без повторов и обхода | А | `test_captcha_page_counts_as_block`, `test_block_starts_cooldown_and_is_not_retried`, `test_rate_limit_answer_is_a_block_not_a_crash` | Пройден |
| 2.4 | Повторные блокировки увеличивают паузу (1 → 24 ч); запросы в очереди не уходят | А | `test_blocks_in_a_row_double_the_pause_up_to_a_day`, `test_queued_request_stops_when_the_one_ahead_got_blocked` | Пройден |
| 2.5 | Пауза и лимит сохраняются после перезапуска | А | `test_state_survives_restart` | Пройден |

## 3. Синхронизация по кнопке и фоновое расписание

| № | Требование | Как | Тесты | Результат |
|---|---|---|---|---|
| 3.1 | Кнопка ставит одно задание на все площадки маршрута | И | `test_request_creates_one_task_per_seller` | Пройден |
| 3.2 | Повторное нажатие присоединяется к идущему заданию, а не создаёт новое | И | `test_second_click_joins_the_running_job`, `test_only_one_active_job_per_route_and_date` | Пройден |
| 3.3 | Свежие данные (< 5 мин) не запрашиваются повторно | И, Б | `test_fresh_data_is_not_synced_again`, `test_sync_button_after_fresh_sync_says_so`, e2e `test_sync_button` | Пройден |
| 3.4 | Ограничение нажатий с одного адреса | И | `test_sync_button_is_rate_limited` | Пройден |
| 3.5 | Запросы пользователей выполняются раньше фоновых | И | `test_people_go_before_the_schedule` | Пройден |
| 3.6 | Одна недоступная площадка не мешает остальным | И | `test_one_blocked_seller_makes_the_job_partial` | Пройден |
| 3.7 | Задание, оставшееся от упавшего воркера, закрывается | И | `test_job_left_running_by_a_dead_worker_is_closed` | Пройден |
| 3.8 | Расписание: ближайшие 7 дней — каждые 3 ч, дальние — каждые 12 ч, очередь не переполняется | И | `test_scheduler` (7 тестов) | Пройден |
| 3.9 | Резкое падение числа поездов отмечается предупреждением | И | `test_sudden_drop_in_trains_is_flagged` | Пройден |

## 4. Интерфейс пользователя

| № | Требование | Как | Тесты | Результат |
|---|---|---|---|---|
| 4.1 | Поиск по городам с подсказками ведёт на выдачу | Б, И | e2e `test_search_from_home`, `test_search_redirects_to_results` | Пройден |
| 4.2 | Выдача сравнивает площадки и тариф РЖД, отмечает лучшую цену и разницу | И | `test_results_compare_sellers_and_reference` | Пройден |
| 4.3 | Показывается время последнего обновления; площадка без данных больше суток не участвует в сравнении | И | `test_running_job_shows_progress_per_seller`, `test_seller_silent_for_a_day_drops_out_of_comparison` | Пройден |
| 4.4 | Новые цены видны сразу после синхронизации | И | `test_new_sync_shows_through_the_cache`, `test_finished_job_refreshes_the_page` | Пройден |
| 4.5 | Фильтры и сортировка без перезагрузки, сохраняются в адресе | Б, И | e2e `test_filters_update_list_without_reload`, `test_filter_and_sort_trains`, `test_results_page_keeps_filters_in_links` | Пройден |
| 4.6 | История цены поезда на графике | Б, И | e2e `test_trip_page_draws_chart`, `test_trip_page_has_history_chart` | Пройден |
| 4.7 | Календарь цен направления отмечает самый дешёвый день | И | `test_calendar_marks_cheapest_day` | Пройден |
| 4.8 | Аналитика: доля «дешевле всех», наценка к тарифу РЖД, разница по классам | И | `test_analytics_report_numbers`, `test_analytics_page` | Пройден |
| 4.9 | Переход на площадку записывается и ведёт только на её домен | Б, И | e2e `test_seller_link_records_click`, `test_go_never_redirects_outside_the_seller` | Пройден |
| 4.10 | Тёмная тема запоминается | Б | e2e `test_theme_toggle_is_remembered` | Пройден |
| 4.11 | Ширина телефона без горизонтальной прокрутки | Б | e2e `test_phone_width` | Пройден |
| 4.12 | Число запросов к БД на страницу ограничено | И | `test_results_page_query_budget`, `test_trip_page_query_budget` | Пройден |
| 4.13 | Своя страница 404, `robots.txt`, `sitemap.xml` | И | `test_unknown_page_uses_custom_404`, `test_robots_and_sitemap` | Пройден |

## 5. Администрирование

| № | Требование | Как | Тесты | Результат |
|---|---|---|---|---|
| 5.1 | Все разделы админки открываются; снимки цен только для чтения | И | `test_admin_changelist_opens`, `test_snapshots_are_read_only` | Пройден |
| 5.2 | Сводка: состояние площадок, «остывает до …» | И | `test_dashboard_renders`, `test_source_health_reports_cooldown` | Пройден |
| 5.3 | Синхронизация направления на 7 дней, выключение площадки | И | `test_sync_week_queues_seven_days`, `test_deactivate_source` | Пройден |
| 5.4 | Подтверждение и объединение вокзалов | И | `test_mark_verified`, `test_merge_stations_moves_trips_and_keeps_names`, `test_merge_refuses_different_cities` | Пройден |
| 5.5 | Поиск кодов нового города у площадок | И | `test_fill_source_ids`, `test_fill_source_ids_keeps_existing` | Пройден |
| 5.6 | Роль «Оператор» | И | `test_setup_roles_is_idempotent` | Пройден |

## 6. Нефункциональные проверки

| № | Требование | Как | Результат |
|---|---|---|---|
| 6.1 | Сверка с сайтами площадок: ≥ 95% совпадений цены и времени (5 направлений × 3 даты) | Р, `verification_sheet` / `verification_score` | 98,5% (135 из 137, Туту и Aviakassa); 2 расхождения — изменение цены и мест за 40 мин между сбором и проверкой |
| 6.2 | Нагрузка 20–50 одновременных пользователей, 95% ответов < 500 мс | `loadtest` на сервере 2 vCPU / 2 ГБ | 95% ответов за 176 мс, 99% — за 329 мс, ошибок нет |
| 6.3 | Работа в Chrome, Firefox, Edge, на телефоне | Р | Ожидает проверки автором |

## Ограничения, выявленные при тестировании

- OneTwoTrip с 22.11.2026 не отвечает на запросы с сервера: ограничение частоты считает всю подсеть хостинга и требует ввода капчи. По принятым правилам сбор при капче прекращается; площадка выключена. Вместе с ней недоступен тариф РЖД (берётся из ответа OneTwoTrip).
- Цены на ближайшие дни меняются в течение часа (динамическое ценообразование), поэтому сверку нужно проводить сразу после сбора.
- Туту показывает разным посетителям разные цены; сервис фиксирует одну сессию в сутки и предупреждает об этом на сайте.
