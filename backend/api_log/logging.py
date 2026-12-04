from user_database.userDB import connect_to_database


def insert_api_log(
    function: str,
    description: str,
    status: str,
    user_id: str | None = None,
) -> str:

    try:
        with connect_to_database() as conn:
            with conn.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO public.log_api
                    (
                        id,
                        date,
                        function,
                        description,
                        status,
                        user_id
                    )
                    VALUES (
                        gen_random_uuid(),
                        NOW(),
                        %s,
                        %s,
                        %s,
                        %s
                    )
                    RETURNING id
                    """,
                    (
                        function,
                        description,
                        status,
                        user_id,
                    ),
                )

                result = cursor.fetchone()

                return str(result[0])

    except Exception as e:
        print(f"Failed to insert API log: {e}")
        raise