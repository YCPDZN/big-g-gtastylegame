// Distant scenery: a flat facade colour lit softly from above, emissive windows, and distance haze.
Shader "BigG/Backdrop"
{
    Properties
    {
        [NoScaleOffset] _MainTex ("Emission map", 2D) = "white" {}
        _BaseColor ("Facade", Color) = (0.02, 0.024, 0.03, 1)
        [HDR] _Emission ("Emission", Color) = (0, 0, 0, 1)
        _HazeColor ("Haze", Color) = (0.05, 0.05, 0.055, 1)
        _HazeDensity ("Haze density", Float) = 0.0012
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry" }
        Cull Off

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
        CBUFFER_START(UnityPerMaterial)
            float4 _BaseColor;
            float4 _Emission;
            float4 _HazeColor;
            float _HazeDensity;
        CBUFFER_END
        struct Attributes { float4 positionOS : POSITION; float3 normalOS : NORMAL; float2 uv : TEXCOORD0; };
        struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; float3 positionWS : TEXCOORD1; float3 normalWS : TEXCOORD2; };
        Varyings Vert(Attributes v)
        {
            Varyings o;
            o.positionWS = TransformObjectToWorld(v.positionOS.xyz);
            o.positionCS = TransformWorldToHClip(o.positionWS);
            o.normalWS = TransformObjectToWorldNormal(v.normalOS);
            o.uv = v.uv;
            return o;
        }
        ENDHLSL

        Pass
        {
            Name "Forward"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            half4 Frag(Varyings i) : SV_Target
            {
                float3 n = normalize(i.normalWS);
                float3 facade = _BaseColor.rgb * (0.55 + 0.45 * n.y + 0.15 * abs(n.x));
                float3 colour = facade + SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, i.uv).rgb * _Emission.rgb;
                float haze = 1.0 - exp(-distance(_WorldSpaceCameraPos, i.positionWS) * _HazeDensity);
                return half4(lerp(colour, _HazeColor.rgb, haze), 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment FragDepth
            half FragDepth(Varyings i) : SV_Target { return i.positionCS.z; }
            ENDHLSL
        }
    }
}
