export interface paths {
    "/api/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Найти загруженные PDF
         * @description Верни страницу каталога документов.
         */
        get: operations["list_documents_api_documents_get"];
        put?: never;
        /**
         * Принять PDF на распознавание
         * @description Прими PDF на распознавание либо верни существующий документ по хешу.
         */
        post: operations["create_document_api_documents_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Узнать статус документа
         * @description Верни текущее состояние для опроса кабинетом.
         */
        get: operations["document_status_api_documents__document_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Посмотреть журнал изменений
         * @description Верни историю изменений документа.
         */
        get: operations["audit_api_documents__document_id__audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Сохранить заполненную форму как черновик
         * @description Сохрани значения незавершённой формы.
         */
        put: operations["save_draft_api_documents__document_id__draft_put"];
        post?: never;
        /**
         * Отменить редактирование несохранённой формы
         * @description Удали текущий черновик по его токену.
         */
        delete: operations["clear_draft_api_documents__document_id__draft_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/equipment.json": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Скачать утверждённую версию JSON
         * @description Отдай утверждённую версию файла оборудования.
         */
        get: operations["download_api_documents__document_id__equipment_json_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/pages/{number}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Посмотреть позиции и исходное распознавание листа
         * @description Верни рабочие позиции одного листа.
         */
        get: operations["page_details_api_documents__document_id__pages__number__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/pages/{number}/reread": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Отправить один лист на повторное распознавание
         * @description Поставь один выбранный лист на повторное распознавание.
         */
        post: operations["reread_page_api_documents__document_id__pages__number__reread_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/pages/{number}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Сохранить правки или подтвердить лист
         * @description Сохрани правки листа или подтверди его сохранённое состояние.
         */
        put: operations["save_review_api_documents__document_id__pages__number__review_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Повторить незавершённое распознавание
         * @description Поставь незавершённые листы в очередь после сбоя.
         */
        post: operations["retry_api_documents__document_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Открыть все листы и сохранённый черновик
         * @description Верни согласованные данные для экрана проверки.
         */
        get: operations["review_snapshot_api_documents__document_id__review_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/verify-remaining": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Подтвердить оставшиеся листы и выпустить JSON
         * @description Подтверди оставшиеся листы на версии предпросмотра.
         */
        post: operations["verify_remaining_api_documents__document_id__verify_remaining_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/documents/{document_id}/verify-remaining/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Посмотреть оставшиеся листы перед подтверждением
         * @description Покажи оставшиеся листы перед массовым подтверждением.
         */
        get: operations["verify_preview_api_documents__document_id__verify_remaining_preview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/healthz": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Проверить хранилище
         * @description Проверь доступность хранилища HTTP-роли.
         */
        get: operations["health_healthz_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * AuditEntry
         * @description Передай запись журнала работы над документом.
         *
         *     Attributes:
         *         actor: Роль, выполнившая действие.
         *         action: Машинное имя действия.
         *         revision: Ревизия, к которой относится событие.
         *         page: Затронутый лист, если указан.
         *         at: Время записи события.
         */
        AuditEntry: {
            /** Action */
            action: string;
            /** Actor */
            actor: string;
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** Page */
            page: number | null;
            /** Revision */
            revision: number;
        };
        /** Body_create_document_api_documents_post */
        Body_create_document_api_documents_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
        };
        /**
         * BulkReviewPreview
         * @description Покажи состав массового подтверждения на одной ревизии.
         *
         *     Attributes:
         *         pages: Номера оставшихся листов.
         *         unavailable_pages: Номера оставшихся листов без JPEG.
         */
        BulkReviewPreview: {
            /** Pages */
            pages: number[];
            /** Revision */
            revision: number;
            /** Unavailable Pages */
            unavailable_pages: number[];
        };
        /**
         * Document
         * @description Передай состояние документа и доступные действия в кабинет.
         *
         *     Attributes:
         *         id: Идентификатор документа.
         *         source: Имя исходного PDF.
         *         sha256: Хеш исходного файла.
         *         status: Текущий этап обработки.
         *         revision: Рабочая версия для контроля конкурентных правок.
         *         total: Число физических листов.
         *         completed: Число успешно распознанных листов.
         *         checked: Число подтверждённых листов.
         *         error: Сообщение о сбое, если обработка остановилась.
         *         actions: Действия, доступные в текущем состоянии.
         */
        Document: {
            /**
             * Actions
             * @description Разрешённые действия для текущего состояния документа
             */
            actions?: ("retry" | "review" | "verify_remaining" | "download")[];
            /**
             * Checked
             * @description Число подтверждённых оператором листов
             */
            checked: number;
            /**
             * Completed
             * @description Число листов с завершённым распознаванием
             */
            completed: number;
            /**
             * Error
             * @description Причина сбоя и следующее действие, если обработка остановилась
             */
            error: string | null;
            /** Id */
            id: string;
            /**
             * Revision
             * @description Версия рабочего результата для защиты от устаревших правок
             */
            revision: number;
            /**
             * Sha256
             * @description Хеш SHA‑256 исходного PDF
             */
            sha256: string;
            /** Source */
            source: string;
            /**
             * Status
             * @description Текущий этап обработки документа
             * @enum {string}
             */
            status: "queued" | "processing" | "failed" | "review" | "ready";
            /**
             * Total
             * @description Число физических листов PDF
             */
            total: number;
        };
        /**
         * Equipment
         * @description Передай одну утверждённую строку в учётную систему.
         *
         *     Attributes:
         *         id: Идентификатор строки.
         *         name: Название оборудования.
         *         position: Обозначение в таблице, если есть.
         *         quantity: Количество с точкой в дробной записи.
         *         unit: Единица количества, если указана.
         *         characteristics: Заполненные характеристики.
         *         source: Номер листа и привязка на скане.
         *         origin: Кто добавил позицию.
         *         edited: Отметка правки машинной находки.
         */
        Equipment: {
            /** Characteristics */
            characteristics: {
                [key: string]: string;
            };
            /**
             * Edited
             * @default false
             */
            edited: boolean;
            /** Id */
            id: string;
            /** Name */
            name: string;
            /**
             * Origin
             * @default luna
             * @enum {string}
             */
            origin: "luna" | "operator";
            /** Position */
            position: string | null;
            /** Quantity */
            quantity: string;
            source: components["schemas"]["EquipmentSource"];
            /** Unit */
            unit: string | null;
        };
        /**
         * EquipmentExport
         * @description Зафиксируй утверждённую версию перечня оборудования.
         *
         *     Attributes:
         *         schema_version: Версия формата обмена.
         *         document_id: Идентификатор документа.
         *         source_file: Имя исходного PDF.
         *         source_sha256: Хеш исходного PDF.
         *         revision: Утверждённая ревизия документа.
         *         pages_checked: Количество подтверждённых листов.
         *         items: Утверждённые позиции оборудования.
         */
        EquipmentExport: {
            /** Document Id */
            document_id: string;
            /** Items */
            items: components["schemas"]["Equipment"][];
            /** Pages Checked */
            pages_checked: number;
            /** Revision */
            revision: number;
            /**
             * Schema Version
             * @constant
             */
            schema_version: "ocr.equipment.v1";
            /** Source File */
            source_file: string;
            /** Source Sha256 */
            source_sha256: string;
        };
        /**
         * EquipmentSource
         * @description Укажи происхождение позиции в утверждённом JSON.
         *
         *     Attributes:
         *         page: Лист исходного PDF.
         *         source_y: Вертикальная точка в процентах от высоты.
         *         source_start_y: Верхняя граница в процентах от высоты.
         *         source_end_y: Нижняя граница в процентах от высоты.
         *         source_left_x: Левая граница в процентах от ширины.
         *         source_right_x: Правая граница в процентах от ширины.
         *         quantity_raw: Печатное количество с указателем примечания, если он был.
         */
        EquipmentSource: {
            /** Page */
            page: number;
            /**
             * Quantity Raw
             * @description Количество в исходной записи с отметкой о примечании
             */
            quantity_raw?: string | null;
            /** Source End Y */
            source_end_y: number | null;
            /** Source Left X */
            source_left_x: number | null;
            /** Source Right X */
            source_right_x: number | null;
            /** Source Start Y */
            source_start_y: number | null;
            /** Source Y */
            source_y: number | null;
        };
        /**
         * ErrorResponse
         * @description Передай отказ операции в читаемом и машинном виде.
         *
         *     Attributes:
         *         code: Код для обработки в кабинете.
         *         message: Сообщение для оператора.
         */
        ErrorResponse: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /**
         * FormDraft
         * @description Сохрани незавершённую форму для восстановления в кабинете.
         *
         *     Attributes:
         *         page: Лист редактируемой позиции.
         *         item_id: Идентификатор позиции, включая ещё не добавленную.
         *         new_item: Форма относится к новой позиции.
         *         values: Введённые оператором значения.
         *         marker: Вертикальная точка привязки в процентах.
         *         manual_x: Горизонтальная точка ручной привязки в процентах.
         *         draft_token: Токен сохранённой формы для следующей операции.
         */
        FormDraft: {
            /**
             * Draft Token
             * @description Токен прежней версии черновика при сохранении
             */
            draft_token?: string | null;
            /** Item Id */
            item_id: string;
            /** Manual X */
            manual_x?: number | null;
            /** Marker */
            marker?: number | null;
            /** New Item */
            new_item: boolean;
            /** Page */
            page: number;
            /** Revision */
            revision: number;
            /** Values */
            values: {
                [key: string]: string;
            };
        };
        /**
         * Health
         * @description Сообщи, что HTTP-роль и PostgreSQL доступны.
         *
         *     Attributes:
         *         status: Признак успешной проверки хранилища.
         */
        Health: {
            /** Status */
            status: string;
        };
        /**
         * Item
         * @description Опиши позицию оборудования и её связь со сканом.
         *
         *     Attributes:
         *         id: Идентификатор позиции в документе.
         *         page: Номер физического листа с единицы.
         *         position: Обозначение в таблице.
         *         name: Наименование оборудования из документа.
         *         quantity: Число из колонки количества.
         *         quantity_raw: Исходное количество с отметкой о примечании.
         *         unit: Единица измерения количества.
         *         equipment_type: Тип оборудования.
         *         manufacturer_model: Производитель или модель.
         *         volume: Объём.
         *         connection_type: Тип соединения.
         *         flow_capacity: Пропускная способность.
         *         flow_rate: Расход.
         *         max_temperature: Предельная температура.
         *         max_pressure: Предельное давление.
         *         diameter: Диаметр.
         *         material: Материал.
         *         accuracy_class: Класс точности.
         *         protection_class: Класс защиты.
         *         other_characteristics: Характеристики, которым нет отдельного поля.
         *         source_y: Вертикальная точка привязки в процентах от высоты.
         *         source_start_y: Верхняя граница в процентах от высоты.
         *         source_end_y: Нижняя граница в процентах от высоты.
         *         source_left_x: Левая граница в процентах от ширины.
         *         source_right_x: Правая граница в процентах от ширины.
         *         from_previous: Позиция продолжается с предыдущего листа.
         *         to_next: Позиция продолжается на следующем листе.
         *         origin: Источник позиции: Luna или оператор.
         *         edited: Оператор изменил находку Luna.
         */
        Item: {
            /**
             * Accuracy Class
             * @default —
             */
            accuracy_class: string;
            /**
             * Connection Type
             * @default —
             */
            connection_type: string;
            /**
             * Diameter
             * @default —
             */
            diameter: string;
            /**
             * Edited
             * @default false
             */
            edited: boolean;
            /**
             * Equipment Type
             * @default —
             */
            equipment_type: string;
            /**
             * Flow Capacity
             * @default —
             */
            flow_capacity: string;
            /**
             * Flow Rate
             * @default —
             */
            flow_rate: string;
            /**
             * From Previous
             * @default false
             */
            from_previous: boolean;
            /** Id */
            id: string;
            /**
             * Manufacturer Model
             * @default —
             */
            manufacturer_model: string;
            /**
             * Material
             * @default —
             */
            material: string;
            /**
             * Max Pressure
             * @default —
             */
            max_pressure: string;
            /**
             * Max Temperature
             * @default —
             */
            max_temperature: string;
            /** Name */
            name: string;
            /**
             * Origin
             * @default luna
             * @enum {string}
             */
            origin: "luna" | "operator";
            /**
             * Other Characteristics
             * @default —
             */
            other_characteristics: string;
            /** Page */
            page: number;
            /**
             * Position
             * @default —
             */
            position: string;
            /**
             * Protection Class
             * @default —
             */
            protection_class: string;
            /** Quantity */
            quantity: string;
            /** Quantity Raw */
            quantity_raw?: string | null;
            /** Source End Y */
            source_end_y?: number | null;
            /** Source Left X */
            source_left_x?: number | null;
            /** Source Right X */
            source_right_x?: number | null;
            /** Source Start Y */
            source_start_y?: number | null;
            /** Source Y */
            source_y?: number | null;
            /**
             * To Next
             * @default false
             */
            to_next: boolean;
            /**
             * Unit
             * @default —
             */
            unit: string;
            /**
             * Volume
             * @default —
             */
            volume: string;
        };
        /**
         * Page
         * @description Передай рабочее состояние одного листа в кабинет.
         *
         *     Attributes:
         *         page: Номер физического листа.
         *         status: Статус распознавания.
         *         checked: Отметка оператора.
         *         items: Список позиций после правок.
         *         rejected: Число отклонённых строк модели.
         *         observed_items: Первоначальные принятые находки Luna. None означает отсутствие
         *             снимка.
         */
        Page: {
            /** Checked */
            checked: boolean;
            /** Items */
            items: components["schemas"]["Item"][];
            /**
             * Observed Items
             * @description Исходные допущенные находки Luna. Null — снимок не сохранился, пустой список — находок не было.
             */
            observed_items?: components["schemas"]["Item"][] | null;
            /** Page */
            page: number;
            /** Rejected */
            rejected: number;
            /**
             * Status
             * @enum {string}
             */
            status: "pending" | "completed" | "error";
        };
        /**
         * PageReview
         * @description Прими позиции листа и решение о подтверждении.
         *
         *     Attributes:
         *         checked: Оператор подтверждает сохранённое состояние.
         *         items: Полный рабочий список позиций листа.
         *         draft_token: Токен черновика, из которого сохранена форма.
         */
        PageReview: {
            /** Checked */
            checked: boolean;
            /**
             * Draft Token
             * @description Версия сохранённого черновика формы
             */
            draft_token?: string | null;
            /** Items */
            items: components["schemas"]["Item"][];
            /** Revision */
            revision: number;
        };
        /**
         * ReviewRevision
         * @description Привяжи команду к версии, которую видел оператор.
         *
         *     Attributes:
         *         revision: Ожидаемая рабочая ревизия документа.
         */
        ReviewRevision: {
            /** Revision */
            revision: number;
        };
        /**
         * ReviewSnapshot
         * @description Передай данные экрана проверки одним ответом.
         *
         *     Attributes:
         *         document: Состояние и ревизия документа.
         *         pages: Рабочие листы по порядку PDF.
         *         attributes: Русские подписи характеристик.
         *         draft: Последняя сохранённая форма при наличии.
         */
        ReviewSnapshot: {
            /** Attributes */
            attributes: {
                [key: string]: string;
            };
            document: components["schemas"]["Document"];
            draft: components["schemas"]["FormDraft"] | null;
            /** Pages */
            pages: components["schemas"]["Page"][];
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    list_documents_api_documents_get: {
        parameters: {
            query?: {
                /** @description Максимум документов за один запрос */
                limit?: number;
                /** @description Курсор из заголовка X-Next-Cursor */
                after?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"][];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    create_document_api_documents_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_create_document_api_documents_post"];
            };
        };
        responses: {
            /** @description OK */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Content Too Large */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    document_status_api_documents__document_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    audit_api_documents__document_id__audit_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditEntry"][];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    save_draft_api_documents__document_id__draft_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FormDraft"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FormDraft"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    clear_draft_api_documents__document_id__draft_delete: {
        parameters: {
            query: {
                revision: number;
                draft_token?: string | null;
            };
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    download_api_documents__document_id__equipment_json_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EquipmentExport"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    page_details_api_documents__document_id__pages__number__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
                number: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    reread_page_api_documents__document_id__pages__number__reread_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
                number: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewRevision"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    save_review_api_documents__document_id__pages__number__review_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
                number: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PageReview"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    retry_api_documents__document_id__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    review_snapshot_api_documents__document_id__review_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewSnapshot"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    verify_remaining_api_documents__document_id__verify_remaining_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewRevision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Document"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    verify_preview_api_documents__document_id__verify_remaining_preview_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BulkReviewPreview"];
                };
            };
            /** @description Not Found */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Conflict */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
    health_healthz_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Health"];
                };
            };
            /** @description Unprocessable Content */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorResponse"];
                };
            };
        };
    };
}
