-- Roblox Studio: put Roblox-style studs on every MeshPart in a model (works on meshes without UVs).
-- 1) Upload assets/studs_overlay.png (Asset Manager > Import, or the MCP upload tool) and paste its id below.
-- 2) Select your model in Explorer, then run this in the Command Bar.
local STUDS_ID = "rbxassetid://PASTE_ID_HERE"
local STUD_SIZE = 1.2 -- studs per tile; smaller = more studs
local model = game.Selection:Get()[1]
for _, p in model:GetDescendants() do
	if p:IsA("MeshPart") then
		for _, d in p:GetChildren() do if d:IsA("Texture") and d.Name == "Studs" then d:Destroy() end end
		for _, face in Enum.NormalId:GetEnumItems() do
			local t = Instance.new("Texture")
			t.Name, t.Face, t.Texture = "Studs", face, STUDS_ID
			t.StudsPerTileU, t.StudsPerTileV = STUD_SIZE, STUD_SIZE
			t.Parent = p
		end
	end
end
