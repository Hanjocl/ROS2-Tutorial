# Installing Fusion360URDFExporter

This add-in for Autodesk Fusion exports a design as a URDF with its meshes, so ROS 2 can use it. You install it once.

## 1. Download

- Open [the tutorial repository](https://github.com/Hanjocl/ROS2-Tutorial), choose **Code**, then **Download ZIP**, and unpack it.
- Or use Git:

  ```powershell
  git clone --depth 1 https://github.com/Hanjocl/ROS2-Tutorial.git
  ```

You only need the folder `Fusion360URDFExporter`.

## 2. Copy it to Fusion

**Windows:** copy the whole folder `Fusion360URDFExporter` to this folder. You can paste the path in the address bar of Explorer:

```text
%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns
```

The result must look like this, without a second `Fusion360URDFExporter` folder inside the first:

```yaml
AddIns/:
  Fusion360URDFExporter/:
    Fusion360URDFExporter.manifest:
    Fusion360URDFExporter.py:
    config/:
    core/:
    guide/:
    resources/:
```

**Mac:** leave the folder in a place where it can stay, and add it in step 3 with the **+** button.

## 3. Start the add-in

1. Open Fusion, and in the **Design** workspace go to **Utilities > Add-Ins > Scripts and Add-Ins** (`Shift + S`).
2. Find **Fusion360URDFExporter** in the list of add-ins. Not there? Press **+** and choose the folder.
3. Run it. Turn on **Run on Startup** if you want it every time Fusion starts.

## 4. Check

The **Add-Ins** panel of the **Utilities** tab now has the button **Export URDF**. How to use it is explained in [4.1 Exporting a URDF from Fusion](https://github.com/Hanjocl/ROS2-Tutorial/wiki/4-1-Exporting-a-URDF-from-Fusion).

## Problems

| Problem | Solution |
| --- | --- |
| The add-in is not in the list | Check that the `.manifest` file is directly inside `AddIns\Fusion360URDFExporter`, then open the window again. |
| There is no **Export URDF** button | Check that the add-in is running and that you are in the **Design** workspace, on the **Utilities** tab. |
| Fusion shows an error when it starts the add-in | Copy the whole folder again. The folders `config`, `core`, `guide` and `resources` must be there. |

## Update or remove

Stop the add-in in **Scripts and Add-Ins** first. Then replace the folder with the new version, or delete it.
